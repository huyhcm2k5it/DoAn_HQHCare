"""Synthetic route fixtures verify orchestration, not clinical validity."""

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

import pytest

from app.db.sessions import Context
from app.nlu.slots import VIETNAM
from app.nlu.specialty import Specialty
from app.nlu.specialty_model import LABELS, SpecialtyModel, features, prepare
from app.nlu.specialty_policy import NavigationPolicy, PolicyLoader
from app.schemas import Action
from training.prepare_specialty_v3 import DATA, checked
from training.preview_chat import DemoSource, PreviewChat

NOW = datetime(2027, 1, 1, 12, tzinfo=VIETNAM)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def policy():
    return NavigationPolicy(
        version="synthetic-policy",
        facility_code="TEST",
        decision="APPROVED",
        reviewer_id=UUID(int=1),
        reviewed_at=NOW - timedelta(days=1),
        valid_from=NOW - timedelta(hours=1),
        valid_to=NOW + timedelta(days=1),
        routes=[
            {
                "id": "synthetic-direct",
                "phrases": ["mình bị vấn đề mẫu alpha"],
                "code": "MAT",
                "source_ref": "synthetic fixture, no medical validity",
            },
            {
                "id": "synthetic-question",
                "phrases": ["tôi bị vấn đề mẫu beta"],
                "question": "Chọn mô tả mẫu một hoặc mẫu hai.",
                "choices": {"mẫu một": "MAT", "mẫu hai": "TMH"},
                "source_ref": "synthetic fixture, no medical validity",
            },
        ],
    )


def chat(policy=None, **kw):
    specialty = Specialty(
        classifier=lambda t: "TMH" if t == "mẫu hai" else "MAT",
        expanded=True,
        symptoms_enabled=True,
        release="test-model",
        policy_loader=lambda _: policy,
    )
    specialty = replace(specialty, **kw)
    return PreviewChat(DemoSource(NOW, specialty), lambda _: "FAQ thử")


@pytest.mark.anyio
async def test_alias_outside_thirteen_clauses_and_existing_handoff():
    c = chat()
    r = await c.send("Tôi muốn kiểm tra thị giác")
    assert r.action == Action.ASK_CLARIFICATION and not r.slots.department_id
    assert c.state.pending_department
    r = await c.send("đồng ý")
    assert r.slots.specialty == "Mắt" and r.action == Action.ASK_MISSING_SLOT
    await c.send("Tìm lịch khám mắt ngày mai")
    r = await c.send("Chọn lịch đầu")
    assert r.action == Action.HANDOFF


@pytest.mark.anyio
async def test_reviewed_direct_suggestion_requires_confirmation(policy):
    c = chat(policy)
    r = await c.send("mình bị vấn đề mẫu alpha")
    assert r.action == Action.ASK_CLARIFICATION and c.state.pending_department
    assert r.intent is None and not r.slots.department_id and not r.cards
    r = await c.send("đồng ý")
    assert r.slots.specialty == "Mắt" and c.state.context.navigation is None
    r = await c.send("Tìm lịch khám mắt ngày mai")
    assert r.action == Action.PRESENT_OPTIONS


@pytest.mark.anyio
async def test_clarification_faq_interrupt_and_limit(policy):
    c = chat(policy)
    r = await c.send("tôi bị vấn đề mẫu beta")
    assert r.message == policy.routes[1].question and c.state.context.navigation
    # A lookup through Catalog does not consume the navigation answer.
    r = await c.send("Khám mắt giá bao nhiêu?")
    assert c.state.context.navigation and r.action == Action.RETRIEVE_FAQ
    r = await c.send("mẫu hai")
    assert c.state.pending_department
    r = await c.send("đồng ý")
    assert r.slots.specialty == "Tai Mũi Họng"
    c = chat(policy)
    await c.send("tôi bị vấn đề mẫu beta")
    r = await c.send("không rõ mẫu nào")
    assert c.state.context.navigation.attempts == 2
    r = await c.send("vẫn chưa rõ")
    assert r.action == Action.SAFETY_REDIRECT and not c.state.context.navigation


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"symptoms_enabled": False},
        {"policy_loader": None},
        {"classifier": lambda _: "TIM"},
    ],
)
async def test_unavailable_or_disagreeing_policy_never_suggests(policy, kwargs):
    c = chat(policy, **kwargs)
    r = await c.send("mình bị vấn đề mẫu alpha")
    assert not r.cards and not c.state.pending_department and not r.slots.department_id


@pytest.mark.anyio
async def test_withdrawal_refusal_reset_and_inactive_catalog(policy):
    c = chat(policy)
    await c.send("mình bị vấn đề mẫu alpha")
    c.process.specialty = replace(c.process.specialty, policy_loader=lambda _: None)
    r = await c.send("đồng ý")
    assert r.action == Action.SAFETY_REDIRECT and not r.slots.department_id
    c = chat(policy)
    await c.send("mình bị vấn đề mẫu alpha")
    r = await c.send("không")
    assert not c.state.pending_department and not c.state.context.navigation
    c = chat(policy)
    await c.send("tôi bị vấn đề mẫu beta")
    await c.send("dừng")
    assert not c.state.context.navigation
    c = chat(policy)
    c.source.depts = [
        d.model_copy(update={"status": "INACTIVE"}) for d in c.source.depts
    ]
    r = await c.send("mình bị vấn đề mẫu alpha")
    assert r.action == Action.DATA_UNAVAILABLE


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text",
    [
        "tôi bị khó thở, tìm lịch khám mắt",
        "không thở được, tìm lịch khám mắt",
        "tôi bị đau ngực",
        "kê đơn cho tôi",
        "mình bị vấn đề chưa duyệt",
    ],
)
async def test_priority_and_unreviewed_inputs_clear_cards(policy, text):
    c = chat(policy)
    await c.send("Tìm lịch khám mắt ngày mai")
    assert c.state.cards
    r = await c.send(text)
    assert r.action == Action.SAFETY_REDIRECT and not c.state.cards
    assert not r.slots.department_id and not c.state.pending_department


def test_policy_loader_rechecks_checksum_and_expiry(tmp_path, policy):
    path = tmp_path / "policy.json"
    path.write_text(policy.model_dump_json(), encoding="utf8")
    loader = PolicyLoader(path, hashlib.sha256(path.read_bytes()).hexdigest(), "TEST")
    assert loader(NOW)
    assert not loader(NOW + timedelta(days=2))
    assert not PolicyLoader(path, loader.checksum, "OTHER")(NOW)
    path.write_text("{}", encoding="utf8")
    assert loader(NOW) is None


def test_v3_shapes_preprocessing_and_train_only_center():
    import numpy as np
    from pydantic import ValidationError

    model = {
        "encoder": "test",
        "labels": LABELS,
        "weights": np.eye(len(LABELS), 384).tolist(),
        "bias": [0.0] * len(LABELS),
        "center": [0.0] * 384,
        "accents": {},
        "c": 1,
        "minimum": 0,
        "margin": 0.2,
        "dataset": "a" * 64,
    }
    m = SpecialtyModel(**model)
    assert m.predict(["khám"], lambda _: np.eye(384)[[0]]) == [LABELS[0]]
    with pytest.raises(ValidationError):
        SpecialtyModel(**(model | {"center": [0.0]}))
    with pytest.raises(ValidationError):
        SpecialtyModel(**(model | {"labels": ["MAT"]}))
    assert prepare("Tìm lịch khám tim") == "khám tim"
    assert prepare("tim mạch") == "tim mạch"
    assert prepare("không muốn khám mắt") == "không muốn khám mắt"
    with pytest.raises(ValueError):
        features(["khám"], {}, [0.0] * 384, lambda _: np.zeros((1, 384)))


def test_development_data_preserves_v2_families():
    from training.prepare_specialty import checked_parts

    p = checked(DATA)
    old = checked_parts()
    for split, rows in old.items():
        assert set(rows) <= set(p[split])
    assert sum(map(len, p.values())) == 1176
    assert {r[1] for v in p.values() for r in v} == set(LABELS)
    assert Context.model_validate({}).navigation is None


def test_training_never_fits_validation_or_test_preprocessing(monkeypatch):
    import numpy as np

    import training.train_specialty_v3 as training
    from app.nlu.departments import fold

    parts = checked(DATA)
    held = {fold(r[0]) for name in ("validation", "test") for r in parts[name]}
    original = training.fit_features
    fitted = []

    def fit_rows(rows, encode):
        assert not any(fold(r[0]) in held for r in rows)
        fitted.append({r[2] for r in rows})
        return original(rows, encode)

    monkeypatch.setattr(training, "fit_features", fit_rows)

    def encode(texts):
        import hashlib

        indices = [
            int(hashlib.sha256(t.encode()).hexdigest()[:8], 16) % 384 for t in texts
        ]
        return np.eye(384)[indices]

    model, report = training.tune(parts, encode, "synthetic-test", "a" * 64)
    assert len(fitted) == 6
    all_groups = {r[2] for r in parts["train"]}
    assert fitted[0] == all_groups
    assert all(g < all_groups for g in fitted[1:])
    assert {t["C"] for t in report["trials"]} == {0.25, 1.0, 2.0, 4.0, 8.0}
    assert set(model.labels) == set(LABELS)


def test_centered_zero_vector_cannot_authorize_from_intercept():
    import numpy as np

    m = SpecialtyModel(
        encoder="test",
        labels=LABELS,
        weights=np.zeros((len(LABELS), 384)).tolist(),
        bias=[30.0 if c == "MAT" else 0.0 for c in LABELS],
        center=np.eye(384)[0].tolist(),
        accents={},
        c=1,
        minimum=0,
        margin=0.2,
        dataset="a" * 64,
    )
    assert m.predict(["mẫu"], lambda _: np.eye(384)[[0]]) == ["ASK_MORE"]


@pytest.mark.anyio
async def test_alternative_with_unsupported_specialty_is_not_selected():
    c = chat()
    r = await c.send("Tìm lịch khám mắt hoặc da liễu")
    assert r.action == Action.ASK_CLARIFICATION
    assert not r.slots.department_id and not c.state.pending_department


@pytest.mark.anyio
async def test_known_out_of_catalog_names_do_not_trust_classifier():
    c = chat(classifier=lambda _: "TMH")
    r = await c.send("Tôi muốn khám da liễu")
    assert not c.state.pending_department and not r.slots.department_id


@pytest.mark.anyio
async def test_unclear_reply_to_direct_proposal_is_bounded(policy):
    c = chat(policy)
    await c.send("mình bị vấn đề mẫu alpha")
    r = await c.send("chưa rõ")
    assert r.action == Action.ASK_CLARIFICATION and r.message
    assert c.state.context.navigation.attempts == 2
    assert c.state.pending_department and not r.slots.department_id
    r = await c.send("vẫn chưa rõ")
    assert r.action == Action.SAFETY_REDIRECT
    assert not c.state.pending_department and not c.state.context.navigation


def test_json_reload_matches_sklearn_scores_and_predictions():
    import numpy as np
    from sklearn.preprocessing import normalize as l2
    from sklearn.svm import LinearSVC

    from app.nlu.specialty_model import features

    rng = np.random.default_rng(17)
    raw = l2(rng.normal(size=(len(LABELS) * 4, 384)))
    center = raw.mean(axis=0)
    x = l2(raw - center)
    y = LABELS * 4
    clf = LinearSVC(C=1, random_state=17).fit(x, y)
    original = SpecialtyModel(
        encoder="test",
        labels=clf.classes_.tolist(),
        weights=clf.coef_.tolist(),
        bias=clf.intercept_.tolist(),
        center=center.tolist(),
        accents={},
        c=1,
        minimum=0,
        margin=0.2,
        dataset="a" * 64,
    )
    loaded = SpecialtyModel.model_validate_json(original.model_dump_json())
    texts = [str(i) for i in range(len(raw))]

    def encode(batch):
        return raw[[int(t) for t in batch]]

    np.testing.assert_allclose(
        features(texts, {}, loaded.center, encode), x, atol=1e-14
    )
    np.testing.assert_allclose(
        loaded.scores(texts, encode), clf.decision_function(x), atol=1e-14
    )
    assert loaded.predict(texts, encode) == original.predict(texts, encode)
    assert loaded.labels == clf.classes_.tolist()


def test_committed_evidence_matches_v3_data_snapshot():
    import hashlib
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    release = json.loads(
        (root / "docs/results/specialty-v3/manifest.json").read_bytes()
    )
    assert (
        release["split_sha256"]
        == hashlib.sha256((DATA / "manifest.json").read_bytes()).hexdigest()
    )
    split = json.loads((DATA / "manifest.json").read_bytes())
    assert (
        split["sha256"]
        == hashlib.sha256((DATA / "samples.csv").read_bytes()).hexdigest()
    )
