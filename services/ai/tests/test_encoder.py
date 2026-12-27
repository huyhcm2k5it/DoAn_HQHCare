import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from app.ml import encoder


@pytest.fixture
def forbid_model_loading(monkeypatch):
    def unexpected_load():
        pytest.fail("Invalid or empty input must not load the model")

    monkeypatch.setattr(encoder, "_get_model", unexpected_load)


def test_empty_input(forbid_model_loading):
    result = encoder.encode([])

    assert result.shape == (0, 384)
    assert result.dtype == np.float32


@pytest.mark.parametrize(
    ("texts", "error"),
    [
        ("Khám mắt", TypeError),
        (None, TypeError),
        (("Khám mắt",), TypeError),
        ([123], TypeError),
        (["Khám mắt", None], TypeError),
        ([""], ValueError),
        (["   \t"], ValueError),
        (["Khám mắt", " "], ValueError),
    ],
)
def test_invalid_input(texts, error, forbid_model_loading):
    with pytest.raises(error):
        encoder.encode(texts)


def test_normalization_and_output_order(monkeypatch):
    calls = []
    expected = np.eye(2, 384, dtype=np.float32)

    def fake_encode(texts, **options):
        calls.append((texts, options))
        return expected.astype(np.float64)

    monkeypatch.setattr(
        encoder,
        "_get_model",
        lambda: SimpleNamespace(encode=fake_encode),
    )

    result = encoder.encode(
        [
            "  TÔI   MUỐN KHÁM MẮT ",
            "Cần giấy tờ gì?",
        ]
    )

    assert calls == [
        (
            ["tôi muốn khám mắt", "cần giấy tờ gì?"],
            {
                "normalize_embeddings": True,
                "convert_to_numpy": True,
                "show_progress_bar": False,
            },
        )
    ]
    np.testing.assert_array_equal(result, expected)
    assert result.dtype == np.float32


@pytest.mark.parametrize(
    "vectors",
    [
        np.eye(1, 384),
        np.eye(2, 383),
        np.full((2, 384), np.nan),
        np.full((2, 384), np.inf),
        np.zeros((2, 384)),
        np.ones((2, 384)),
    ],
)
def test_invalid_vectors(monkeypatch, vectors):
    model = SimpleNamespace(encode=lambda *args, **kwargs: vectors)
    monkeypatch.setattr(encoder, "_get_model", lambda: model)

    with pytest.raises(ValueError):
        encoder.encode(["Khám mắt", "Cần giấy tờ gì?"])


@pytest.fixture
def model_loader(monkeypatch, tmp_path):
    monkeypatch.delenv("AI_RELEASE_DIR", raising=False)
    config_path = tmp_path / "encoder-config.json"
    config_path.write_text(
        json.dumps({"revision": "test-revision", "max_sequence_length": 128}),
        encoding="utf-8",
    )
    folder = tmp_path / "artifacts/releases/encoders/test-revision/pytorch"
    folder.mkdir(parents=True)

    calls = []
    model = SimpleNamespace(
        max_seq_length=128,
        get_embedding_dimension=lambda: 384,
    )

    def constructor(path, **options):
        calls.append((path, options))
        return model

    module = ModuleType("sentence_transformers")
    module.SentenceTransformer = constructor
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    monkeypatch.setattr(encoder, "ROOT", tmp_path)
    monkeypatch.setattr(encoder, "CONFIG_PATH", config_path)
    monkeypatch.setattr(encoder, "_model", None)
    monkeypatch.setattr(encoder, "_model_lock", Lock())
    return SimpleNamespace(folder=folder, model=model, calls=calls, module=module)


def test_model_is_loaded_once(model_loader):
    first = encoder._get_model()
    second = encoder._get_model()

    assert first is model_loader.model
    assert second is first
    assert model_loader.calls == [
        (
            str(model_loader.folder),
            {"device": "cpu", "local_files_only": True},
        )
    ]


def test_encoder_uses_the_same_release_mount_as_registry(
    monkeypatch, model_loader, tmp_path
):
    root = tmp_path / "mounted"
    folder = root / "encoders/test-revision/pytorch"
    folder.mkdir(parents=True)
    monkeypatch.setenv("AI_RELEASE_DIR", str(root))
    assert encoder._get_model() is model_loader.model
    assert model_loader.calls[0][0] == str(folder)


def test_concurrent_callers_share_one_model(monkeypatch, model_loader):
    loading = Event()
    release = Event()
    second_attempt = Event()

    class ObservedLock:
        def __init__(self):
            self.lock = Lock()

        def __enter__(self):
            if loading.is_set():
                second_attempt.set()
            self.lock.acquire()

        def __exit__(self, *args):
            self.lock.release()

    constructor = model_loader.module.SentenceTransformer

    def delayed_constructor(path, **options):
        loading.set()
        if not release.wait(timeout=5):
            raise TimeoutError("Test did not release model initialization")
        return constructor(path, **options)

    monkeypatch.setattr(encoder, "_model_lock", ObservedLock())
    monkeypatch.setattr(model_loader.module, "SentenceTransformer", delayed_constructor)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(encoder._get_model)
        try:
            assert loading.wait(timeout=5), "First caller did not start loading"
            second = pool.submit(encoder._get_model)
            assert second_attempt.wait(timeout=5), "Second caller did not reach lock"
            assert not second.done()
        finally:
            release.set()

        assert first.result(timeout=5) is model_loader.model
        assert second.result(timeout=5) is model_loader.model

    assert len(model_loader.calls) == 1


def test_failed_load_can_be_retried(monkeypatch, model_loader):
    constructor = model_loader.module.SentenceTransformer
    attempts = []

    def fail_once(path, **options):
        attempts.append(path)
        if len(attempts) == 1:
            raise OSError("Incomplete local model")
        return constructor(path, **options)

    monkeypatch.setattr(model_loader.module, "SentenceTransformer", fail_once)

    with pytest.raises(OSError, match="Incomplete local model"):
        encoder._get_model()

    assert encoder._model is None
    assert encoder._get_model() is model_loader.model
    assert encoder._get_model() is model_loader.model
    assert len(attempts) == 2


@pytest.mark.parametrize(
    ("dimension", "token_limit", "message"),
    [(383, 128, "384-dimensional"), (384, 256, "token limit")],
)
def test_incompatible_model_is_not_cached(
    model_loader, dimension, token_limit, message
):
    model_loader.model.get_embedding_dimension = lambda: dimension
    model_loader.model.max_seq_length = token_limit

    with pytest.raises(ValueError, match=message):
        encoder._get_model()

    assert encoder._model is None
