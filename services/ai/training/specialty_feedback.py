"""Manual, consent-checked service labels for the next offline training run."""

import re
from typing import Literal

from pydantic import TypeAdapter, ValidationError

from app.db.feedback import FeedbackStore
from app.nlu.departments import NAMES, fold
from training.review_feedback import Curated


class ReviewedPhrase(Curated):
    department_code: str
    service_label_verified: Literal[True]


def from_reviews(samples, rows, parts):
    eligible = {
        r["review_id"]: r
        for r in rows
        if r["decision"] == "APPROVED"
        and r["consent_to_train"]
        and r["consent_to_review"]
    }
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
            or labels.setdefault(group, code) != code
            or fold(row["utterance"] or "") in blocked
            or not fold(t)
            or fold(t) in seen
            or len(t) > 180
            or not re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+)*", t)
        ):
            raise ValueError(
                "Invalid, overlapping or no longer approved specialty feedback"
            )
        seen.add(fold(t))
        ids.add(sample.review_id)
        result.append((t, code, group))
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
