import csv
import hashlib
import json
from datetime import datetime
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest

from app.ml.specialty_package import save, seal, verify_folder
from app.nlu.slots import VIETNAM
from app.nlu.specialty_model import LABELS, SpecialtyModel
from app.nlu.specialty_policy import NavigationPolicy, PolicyLoader
from app.retrieval.minilm import EncoderSpec
from training import chatbot_bundle
from training.package_specialty import export, install
from training.prepare_specialty_v3 import DATA, checked
from training.train_specialty_v3 import checked_symptom_eval


@pytest.fixture
def package(tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    model = SpecialtyModel(
        preprocessing_version="svm2-r3-v1",
        encoder=EncoderSpec.local().revision,
        labels=LABELS,
        weights=np.eye(len(LABELS), 384).tolist(),
        bias=[0.0] * len(LABELS),
        center=[0.0] * 384,
        accents={},
        c=2,
        minimum=0,
        margin=0.75,
        dataset="a" * 64,
    )
    save(folder / "specialty-model.json", model.model_dump())
    save(
        folder / "manifest.json",
        {
            "release": "verified-unit",
            "dataset": model.dataset,
            "selected": {"C": 2, "minimum": 0, "margin": 0.75},
        },
    )
    seal(folder)
    return folder


def test_roundtrip_integrity_and_no_overwrite(package, tmp_path):
    archive = tmp_path / "model.zip"
    export(package, archive)
    dest = install(archive, tmp_path / "installed")
    assert verify_folder(dest) == verify_folder(package)
    assert install(archive, tmp_path / "installed") == dest
    (dest / "specialty-model.json").write_text("{}")
    with pytest.raises(ValueError):
        install(archive, tmp_path / "installed")


@pytest.mark.parametrize(
    "field", ["pipeline_sha256", "encoder_revision", "preprocessing_version"]
)
def test_rejects_incompatible_manifest(package, field):
    m = json.loads((package / "manifest.json").read_bytes())
    m[field] = "wrong"
    save(package / "manifest.json", m)
    with pytest.raises(ValueError):
        verify_folder(package)


def test_rejects_damaged_bytes_and_extra_file(package):
    (package / "README.md").write_text("unexpected")
    with pytest.raises(ValueError):
        verify_folder(package)
    (package / "README.md").unlink()
    (package / "specialty-model.json").write_text("{}")
    with pytest.raises(ValueError):
        verify_folder(package)


@pytest.mark.parametrize(
    "name", ["../outside.json", "/absolute.json", "C:/secret", "folder\\bad.json"]
)
def test_zip_paths_rejected(tmp_path, name):
    archive = tmp_path / "unsafe.zip"
    with ZipFile(archive, "w") as z:
        z.writestr(name, "{}")
    with pytest.raises(ValueError):
        install(archive, tmp_path / "root")
    assert not (tmp_path / "outside.json").exists()


def test_draft_never_impersonates_approved_or_loads_by_default(tmp_path):
    raw = (DATA / "navigation-policy.json").read_bytes()
    draft = NavigationPolicy.model_validate_json(raw)
    assert draft.decision == "DRAFT" and draft.reviewer_id is None
    assert not draft.clinically_validated
    path = tmp_path / "policy.json"
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    now = datetime(2027, 1, 1, 12, tzinfo=VIETNAM)
    assert PolicyLoader(path, digest, "HQH-DEV")(now) is None
    assert PolicyLoader(path, digest, "HQH-DEV", allow_research=True)(now)
    claimed = draft.model_dump(mode="json") | {"decision": "APPROVED"}
    with pytest.raises(ValueError):
        NavigationPolicy.model_validate(claimed)


def test_eval_checks_hashes_and_family_overlap(tmp_path):
    parts = checked(DATA)
    p = tmp_path / "sample.csv"
    with p.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["text", "target", "family_id"])
        w.writeheader()
        w.writerow(
            {
                "text": "novel symptom wording",
                "target": "MAT",
                "family_id": parts["train"][0][2],
            }
        )
    save(
        p.with_suffix(".manifest.json"),
        {"count": 1, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()},
    )
    with pytest.raises(ValueError, match="overlapping"):
        checked_symptom_eval(p, parts)
    p.write_text(
        p.read_text().replace(parts["train"][0][2], "new-family"), encoding="utf8"
    )
    with pytest.raises(ValueError, match="manifest"):
        checked_symptom_eval(p, parts)


def test_legacy_preprocessing_is_frozen():
    from app.nlu.specialty_legacy import features

    model = SpecialtyModel(
        encoder="test",
        labels=LABELS,
        weights=np.zeros((11, 384)).tolist(),
        bias=[0.0] * 11,
        center=[0.0] * 384,
        accents={"mat": "mắt"},
        c=1,
        minimum=0,
        margin=0.1,
        dataset="a" * 64,
    )
    seen = []

    def encode(texts):
        seen.extend(texts)
        return np.eye(384)[[0] * len(texts)]

    a = model.vectors(["kham tui mat"], encode)
    assert seen == ["kham tui mắt"]
    np.testing.assert_allclose(
        a, features(["kham tui mat"], model.accents, model.center, encode)
    )


def test_team_transfer_does_not_unpickle_or_activate(package, tmp_path, monkeypatch):
    root = tmp_path / "releases"
    root.mkdir()
    import shutil

    shutil.copytree(package, root / "specialty/verified-unit")
    for name in (*chatbot_bundle.INTENT, "tuned/M3.joblib"):
        p = root / "intent-one" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}")
    faq = root / "faq/faq-one"
    faq.mkdir(parents=True)
    (faq / "drafts.json").write_text("[]")
    (faq / "report.json").write_text("{}")
    monkeypatch.setattr(
        chatbot_bundle,
        "check_bundle",
        lambda *a: (SimpleNamespace(name="M3"), None, None),
    )
    archive = tmp_path / "team.zip"
    chatbot_bundle.export(
        root,
        archive,
        intent="intent-one",
        specialty="verified-unit",
        faq="faq-one",
        rules="rules-one",
        faq_preview=True,
    )
    import joblib

    monkeypatch.setattr(
        joblib, "load", lambda *a: pytest.fail("import must not execute pickle")
    )
    lock = chatbot_bundle.install(archive, tmp_path / "target")
    assert lock["intent"] == "intent-one"
    assert not (tmp_path / "target/.env").exists()
    assert chatbot_bundle.install(archive, tmp_path / "target") == lock
