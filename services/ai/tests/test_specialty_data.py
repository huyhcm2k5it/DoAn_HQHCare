from uuid import uuid4

import pytest

from app.clients.catalog import Department
from app.nlu.departments import dictionary, verified_department
from training.prepare_specialty import DEMO, prepare


def test_historical_demo_group_split():
    parts = prepare(DEMO, legacy=True)
    assert list(map(len, parts.values())) == [112, 16, 32]
    assert len({g for rows in parts.values() for _, _, g in rows}) == 40
    with pytest.raises(ValueError):
        prepare(DEMO[:-1], legacy=True)
    with pytest.raises(ValueError):
        prepare(DEMO + DEMO, legacy=True)


def test_catalog_binding():
    code = dictionary("khám mat")
    assert code == "MAT"
    assert dictionary("Mắt và da liễu") is None
    dept = Department(id=uuid4(), code=code, name="Mắt", status="ACTIVE")
    assert verified_department(code, [dept]) == dept
    for change in ({"name": "Da liễu"}, {"status": "INACTIVE"}):
        assert verified_department(code, [dept.model_copy(update=change)]) is None


def test_face_is_not_eye():
    for text in ("khám da mặt", "kham da mat", "khám mặt", "răng hàm mặt"):
        assert dictionary(text) is None
    assert dictionary("khám mắt") == "MAT"
    assert dictionary("khám da liễu vùng mặt") is None
    bad = Department(id=uuid4(), code="MAT", name="Mặt", status="ACTIVE")
    assert verified_department(bad.code, [bad]) is None


def test_no_leak_across_split():
    from app.nlu.departments import fold

    splits = prepare(DEMO, legacy=True)
    seen = set()
    for rows in splits.values():
        keys = {fold(t) for t, _, _ in rows}
        assert not seen.intersection(keys)
        seen.update(keys)


def test_v2_exactly_nine_balanced_labels_and_disjoint_families():
    from collections import Counter

    from app.nlu.departments import NAMES, fold
    from training.prepare_specialty import checked_parts

    parts = checked_parts()
    assert set(NAMES) == {
        "NOI",
        "NGOAI",
        "NHI",
        "TMH",
        "MAT",
        "TIM",
        "TIEUHOA",
        "CXK",
        "HOHAP",
    }
    seen, groups = set(), set()
    for part, n in (("train", 84), ("validation", 12), ("test", 24)):
        rows = parts[part]
        assert Counter(code for _, code, _ in rows) == dict.fromkeys(NAMES, n)
        for text, code, group in rows:
            assert group.startswith(code + "-") and group not in groups
            assert fold(text) not in seen
            seen.add(fold(text))
        groups.update(g for _, _, g in rows)
    assert len(seen) == 1080 and len(groups) == 270


def test_v2_rejects_changed_source_or_cross_group_duplicate(tmp_path, monkeypatch):
    from training import prepare_specialty as v2

    source = v2.CSV.read_text(encoding="utf8").splitlines()
    path = tmp_path / "changed.csv"
    header, first, *rest = source
    path.write_text("\n".join([header, first + " mới", *rest]), encoding="utf8")
    monkeypatch.setattr(v2, "CSV", path)
    with pytest.raises(ValueError, match="locked"):
        v2.checked_parts()
    # A case-only or accent-only variation of a different family must not leak.
    rest[3] = rest[3].rsplit(",", 1)[0] + "," + first.split(",", 2)[-1].upper()
    path.write_text("\n".join([header, first, *rest]), encoding="utf8")
    with pytest.raises(ValueError, match="Overlapping"):
        v2.prepare([path])
