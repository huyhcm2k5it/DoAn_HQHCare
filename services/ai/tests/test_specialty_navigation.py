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
        classifier=lambda t: "TMH" if "mẫu hai" in t else "MAT",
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
    assert policy.routes[1].question in r.message and c.state.context.navigation
    assert "1. mẫu một" in r.message and "2. mẫu hai" in r.message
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
    assert {t["C"] for t in report["trials"]} == {0.25, 0.5, 1.0, 2.0, 4.0, 8.0}
    assert {t["class_weight"] for t in report["trials"]} == {None, "balanced"}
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
        preprocessing_version="svm2-r3-v1",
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


def test_navigation_context_backward_compatible_and_bounded():
    from pydantic import ValidationError

    from app.db.sessions import NavigationContext

    old = NavigationContext.model_validate(
        {
            "route_id": "r1",
            "policy_version": "p1",
            "model_version": "m1",
            "attempts": 1,
        }
    )
    assert old.symptom_text is None and old.clarified_answers == []
    new = NavigationContext(
        route_id="r1",
        policy_version="p1",
        model_version="m1",
        attempts=2,
        symptom_text="đau bụng âm ỉ",
        clarified_answers=["đau thượng vị ợ chua đầy hơi sau ăn"],
    )
    reloaded = NavigationContext.model_validate_json(new.model_dump_json())
    assert reloaded == new
    with pytest.raises(ValidationError):
        NavigationContext(
            route_id="r1",
            policy_version="p1",
            model_version="m1",
            attempts=1,
            clarified_answers=["x" * 301],
        )


def test_model_prefix_and_phrase_accent_restoration():
    from app.nlu.specialty_model import fit_accents, prepare, restored

    assert prepare("Tìm lịch khám tim") == "khám tim"
    assert prepare("cho toi xin lich kham day chang") == "kham day chang"
    assert prepare("tim cho kham tui mat") == "kham tui mat"
    assert prepare("giup toi dang ky kham duong mat") == "kham duong mat"
    assert prepare("cho em hoi ve kham ngoai gan mat") == "kham ngoai gan mat"
    assert prepare("tim cho be") == "tim cho be"
    assert prepare("tim mạch") == "tim mạch"
    assert prepare("nội tổng quát") == "nội tổng quát"
    assert prepare("mắt mờ") == "mắt mờ"
    assert prepare("nhi khoa") == "nhi khoa"
    assert prepare("không muốn khám mắt") == "không muốn khám mắt"
    assert prepare("tôi muốn khám răng") == "tôi muốn khám răng"
    assert prepare("Tôi bị đau bụng âm ỉ") == "đau bụng âm ỉ"
    assert prepare("minh dang bi dau hong") == "dau hong"
    assert prepare("Bé bị ho nhẹ và sổ mũi") == "bé bị ho nhẹ và sổ mũi"
    assert prepare("Tôi không bị đau mắt") == "tôi không bị đau mắt"

    accents = fit_accents(
        [
            "khám mắt",
            "khám túi mật",
            "khám đường mật",
            "khám gan mật",
            "khám trẻ mẫu giáo",
            "đăng ký khám",
            "lấy ráy tai",
        ]
    )
    assert "mat" not in accents and "mau" not in accents and "tai" not in accents
    assert "dang" not in accents and "ky" not in accents
    assert accents["kham mat"] == "khám mắt"
    assert accents["tui mat"] == "túi mật"
    assert accents["duong mat"] == "đường mật"
    assert accents["gan mat"] == "gan mật"
    # Even if an old dict contains ambiguous 1-grams, runtime skips them.
    assert restored(
        ["kham tui mat", "kham mat"], {"mat": "mắt", "kham mat": "khám mắt"}
    ) == [
        "kham tui mat",
        "khám mắt",
    ]


def test_policy_route_choices_and_ambiguity_guards(policy):
    assert policy.route("mình bị vấn đề mẫu alpha").id == "synthetic-direct"
    assert policy.route("minh bi van de mau alpha").id == "synthetic-direct"
    assert (
        policy.route("cho tôi hỏi mình bị vấn đề mẫu alpha ạ").id == "synthetic-direct"
    )
    assert policy.route("tôi không bị vấn đề mẫu alpha") is None
    assert policy.route("mình bị vấn đề mẫu alpha hoặc tôi bị vấn đề mẫu beta") is None
    assert policy.route("mình bị vấn đề chưa duyệt") is None
    assert policy.route("tôi bị khám da liễu và vấn đề mẫu alpha") is None

    clarify = policy.routes[1]
    assert clarify.match_choice("mẫu một") == "MAT"
    assert clarify.match_choice("mau hai") == "TMH"
    assert clarify.match_choice("1") == "MAT"
    assert clarify.match_choice("chọn số 2") == "TMH"
    assert clarify.match_choice("thứ nhất") == "MAT"
    assert clarify.match_choice("thứ hai") == "TMH"
    assert clarify.match_choice("chọn mẫu hai nhé") == "TMH"
    assert clarify.match_choice("không chọn 1") is None
    assert clarify.match_choice("không phải mẫu một") is None
    assert clarify.match_choice("mẫu một hay mẫu hai") is None
    assert clarify.match_choice("1 hay 2") is None

    # Eye and nhi ambiguity checks on shipped dev policy.
    import json

    from app.dialogue.safety import booking_only, priority_redirect
    from app.dialogue.specialty_navigation import symptom_request
    from app.nlu.departments import NAMES
    from training.train_specialty_v3 import checked_symptom_eval, clinical_rows

    shipped = NavigationPolicy.model_validate_json(
        (DATA / "navigation-policy.json").read_bytes()
    )
    assert {r.code for r in shipped.routes if r.code} == set(NAMES)
    assert {c for r in shipped.routes if r.choices for c in r.choices.values()} == set(
        NAMES
    )
    for route in shipped.routes:
        for phrase in route.phrases:
            assert not priority_redirect(phrase), phrase
            assert not booking_only(phrase), phrase
            assert symptom_request(phrase), phrase
            hit = shipped.route(phrase)
            assert hit and hit.id == route.id, phrase
        for choice, code in route.choices.items():
            assert not priority_redirect(choice), choice
            assert route.match_choice(choice) == code, choice
    assert shipped.route("tôi bị đau mặt") is None
    assert shipped.route("tôi bị đau túi mật") is None
    assert shipped.route("tôi bị đau đường mật") is None
    assert shipped.route("tôi bị đau mắt cá chân") is None
    assert shipped.route("tôi bị đau da mặt") is None
    assert shipped.route("tôi bị ù màng nhĩ") is None
    assert shipped.route("đo nhĩ lượng") is None
    assert shipped.route("đau bụng âm ỉ và mờ mắt khi nhìn bảng từ xa") is None
    # Verify non-overlapping independent symptom eval set.
    parts = checked(DATA)
    clinical = clinical_rows(shipped, parts)
    se_rows = checked_symptom_eval(DATA / "symptom-eval.csv", parts, clinical)
    se_manifest = json.loads((DATA / "symptom-eval.manifest.json").read_bytes())
    assert len(se_rows) == se_manifest["count"]
    assert (
        hashlib.sha256((DATA / "symptom-eval.csv").read_bytes()).hexdigest()
        == se_manifest["sha256"]
    )
    assert not any(priority_redirect(t) for t, _, _ in se_rows)


@pytest.mark.anyio
async def test_multi_turn_clarification_concatenates_context_and_supports_numbered_choice(
    policy,
):
    seen_texts = []

    def tracking_classifier(t):
        seen_texts.append(t)
        return "TMH" if "mẫu hai" in t else "MAT"

    c = chat(policy, classifier=tracking_classifier)
    r = await c.send("tôi bị vấn đề mẫu beta")
    assert r.action == Action.ASK_CLARIFICATION
    assert c.state.context.navigation.symptom_text == "tôi bị vấn đề mẫu beta"
    # Interrupt with FAQ preserves navigation context and reminds user to continue.
    r = await c.send("Khám mắt giá bao nhiêu?")
    assert r.action == Action.RETRIEVE_FAQ
    assert c.state.context.navigation.symptom_text == "tôi bị vấn đề mẫu beta"
    assert "nơi khám" in r.message
    # Answer with ordinal "số 2" -> resolves to reviewed choice "mẫu hai" -> TMH.
    r = await c.send("số 2")
    assert c.state.pending_department
    assert seen_texts == ["tôi bị vấn đề mẫu beta. mẫu hai"]
    assert c.state.context.navigation.clarified_answers == ["số 2"]
    r = await c.send("đồng ý")
    assert r.slots.specialty == "Tai Mũi Họng" and c.state.context.navigation is None


@pytest.mark.anyio
async def test_two_turn_fallback_only_when_combined_abstains_not_disagrees(policy):
    seen = []

    def abstaining_then_agreeing(t):
        seen.append(t)
        return "ASK_MORE" if "." in t else "TMH"

    c = chat(policy, classifier=abstaining_then_agreeing)
    await c.send("tôi bị vấn đề mẫu beta")
    r = await c.send("2")
    assert r.action == Action.ASK_CLARIFICATION and c.state.pending_department
    assert seen == ["tôi bị vấn đề mẫu beta. mẫu hai", "mẫu hai"]

    # If the combined utterance actively predicts another department, never fall back.
    seen_conflict = []

    def conflicting(t):
        seen_conflict.append(t)
        return "MAT" if "." in t else "TMH"

    c2 = chat(policy, classifier=conflicting)
    await c2.send("tôi bị vấn đề mẫu beta")
    r2 = await c2.send("2")
    assert r2.action == Action.ASK_CLARIFICATION and not c2.state.pending_department
    assert seen_conflict == ["tôi bị vấn đề mẫu beta. mẫu hai"]


def test_safety_and_symptom_request_coverage():
    from app.dialogue.safety import booking_only, priority_redirect
    from app.dialogue.specialty_navigation import symptom_request

    for emergency in (
        "tôi bị khó thở",
        "người nhà ngất xỉu",
        "bé bị sốt cao co giật",
        "đau thắt ngực trái",
        "có dấu hiệu đột quỵ",
        "bị ho ra máu",
        "tôi bị ngộ độc thực phẩm",
        "tôi muốn tự hại",
        "bị bỏng nặng ở tay",
        "tôi bị sưng mặt đột ngột",
        "chẩn đoán giúp tôi bị bệnh gì",
        "kê toa kháng sinh cho tôi",
        "liều dùng thuốc hạ sốt",
        "cách chữa bệnh đau dạ dày",
        "tôi có nguy hiểm không",
    ):
        assert priority_redirect(emergency), emergency
        assert not booking_only(emergency), emergency
    for safe_booking in (
        "Tìm lịch khám mắt ngày mai",
        "Đặt lịch tư vấn cai thuốc lá",
        "Đặt lịch khám nội tổng quát",
    ):
        assert not priority_redirect(safe_booking), safe_booking
    for sym in (
        "bé bị ho nhẹ và sổ mũi",
        "mắt khô rát và mỏi khi dùng máy tính",
        "đau rát họng khi nuốt",
        "ợ chua trào ngược sau bữa ăn",
        "huyết áp đo tại nhà hay tăng cao",
        "vết mổ cũ hơi sưng nhẹ",
        "ngủ không sâu giấc nhiều tuần",
    ):
        assert symptom_request(sym), sym
    for non_sym in (
        "Tìm lịch khám mắt ngày mai",
        "Đặt lịch khám nội",
        "Khám mắt ở đâu?",
        "Khám mắt giá bao nhiêu?",
        "Đo mắt",
        "Mổ mắt",
        "Kiểm tra hai đầu gối",
        "Giấy tờ cần mang khi khám?",
    ):
        assert not symptom_request(non_sym), non_sym
