"""Manual, consent-checked service and symptom labels for offline training runs."""

import re
from typing import Literal

from pydantic import Field, TypeAdapter, ValidationError

from app.db.feedback import FeedbackStore
from app.nlu.departments import NAMES, fold
from training.review_feedback import Curated

_SYMPTOM_TARGETS = frozenset(NAMES) | {"ASK_MORE"}


class ReviewedPhrase(Curated):
    department_code: str
    service_label_verified: Literal[True]


class ReviewedSymptom(Curated):
    target: str
    symptom_label_verified: Literal[True]
    policy_version: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")


def _eligible_rows(rows):
    return {
        r["review_id"]: r
        for r in rows
        if r["decision"] == "APPROVED"
        and r["consent_to_train"]
        and r["consent_to_review"]
    }


def _clean_text(t: str) -> bool:
    return (
        bool(fold(t))
        and len(t) <= 180
        and bool(re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+)*", t))
    )


def from_reviews(samples, rows, parts):
    eligible = _eligible_rows(rows)
    reserved = {g for split in parts.values() for _, _, g in split}
    seen = {fold(t) for split in parts.values() for t, _, _ in split}
    blocked = {fold(t) for split in ("validation", "test") for t, _, _ in parts[split]}
    ids = set()
    labels = {}
    result = []
    for sample in samples:
        row = eligible.get(sample.review_id)
        code, group, t = sample.department_code, sample.group_id, sample.text
        if (
            not row
            or sample.review_id in ids
            or code not in NAMES
            or group in reserved
            or not group.startswith("FB-")
            or group.startswith("FB-SYM-")
            or labels.setdefault(group, code) != code
            or fold(row["utterance"] or "") in blocked
            or not _clean_text(t)
            or fold(t) in seen
        ):
            raise ValueError(
                "Invalid, overlapping or no longer approved specialty feedback"
            )
        seen.add(fold(t))
        ids.add(sample.review_id)
        result.append((t, code, group))
    return result


def from_symptom_reviews(samples, rows, parts, *, active_policy_version: str):
    if not active_policy_version:
        raise ValueError("Active navigation policy version is required")
    eligible = _eligible_rows(rows)
    reserved = {g for split in parts.values() for _, _, g in split}
    seen = {fold(t) for split in parts.values() for t, _, _ in split}
    blocked = {fold(t) for split in ("validation", "test") for t, _, _ in parts[split]}
    ids = set()
    labels = {}
    result = []
    for sample in samples:
        row = eligible.get(sample.review_id)
        target, group, t = sample.target, sample.group_id, sample.text
        if (
            not row
            or sample.review_id in ids
            or sample.policy_version != active_policy_version
            or target not in _SYMPTOM_TARGETS
            or group in reserved
            or not group.startswith("FB-SYM-")
            or labels.setdefault(group, target) != target
            or fold(row["utterance"] or "") in blocked
            or not _clean_text(t)
            or fold(t) in seen
        ):
            raise ValueError(
                "Invalid, overlapping or unapproved symptom specialty feedback"
            )
        seen.add(fold(t))
        ids.add(sample.review_id)
        result.append((t, target, group))
    return result


def load_reviews(path, parts):
    from app.db.connection import database

    try:
        samples = TypeAdapter(list[ReviewedPhrase]).validate_json(path.read_bytes())
    except ValidationError:
        raise ValueError("Invalid specialty feedback file") from None
    if not samples:
        raise ValueError("Empty feedback batch")
    engine = database()
    try:
        return from_reviews(
            samples, FeedbackStore(engine).current(for_training=True), parts
        )
    finally:
        engine.dispose()


def load_symptom_reviews(path, parts, *, active_policy_version: str):
    from app.db.connection import database

    try:
        samples = TypeAdapter(list[ReviewedSymptom]).validate_json(path.read_bytes())
    except ValidationError:
        raise ValueError("Invalid symptom feedback file") from None
    if not samples:
        raise ValueError("Empty symptom feedback batch")
    engine = database()
    try:
        return from_symptom_reviews(
            samples,
            FeedbackStore(engine).current(for_training=True),
            parts,
            active_policy_version=active_policy_version,
        )
    finally:
        engine.dispose()
