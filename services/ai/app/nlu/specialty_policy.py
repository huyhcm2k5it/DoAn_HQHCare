"""Reviewed navigation content. The application ships no approved clinical routes."""

import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.nlu.departments import NAMES, canonical, eye_ambiguity, fold, nhi_ambiguity

_NEGATION_BEFORE = re.compile(
    r"(?:^| )(?:không|khong|ko|chưa|chua|hết|het|đừng|chẳng|chang)(?: (?:bị|bi|có|co|còn|con|phải|phai|thấy|thay|chọn|chon))?$"
)
_DISJUNCTION = re.compile(r"\b(?:hay|hoặc|hoac)\b")
_OUT_OF_CATALOG = re.compile(
    r"\b(?:da lieu|rang ham mat|rang mieng|nha khoa|san phu|phu khoa|san khoa)\b"
)
_CHOICE_PREFIX = re.compile(
    r"^(?:(?:mình|minh|tôi|toi|em|bé|be|con) )?"
    r"(?:chọn|chon|bị|bi|đáp án là|dap an la|câu trả lời là|cau tra loi la) "
)
_CHOICE_SUFFIX = re.compile(r"(?: (?:ạ|nhé|nhe|nha|ơi|oi|đi|di))+$")
_CHOICE_NUMBER = re.compile(
    r"^(?:(?:chọn|chon) )?"
    r"(?:(?:lựa chọn|lua chon|phương án|phuong an|mục|muc|số|so|cái|cai|đáp án|dap an|ý|y) )?"
    r"([1-8])$"
)
_ORDINAL_MAP = {
    "thứ nhất": 1,
    "thu nhat": 1,
    "đầu tiên": 1,
    "dau tien": 1,
    "số một": 1,
    "so mot": 1,
    "thứ hai": 2,
    "thu hai": 2,
    "số hai": 2,
    "so hai": 2,
    "thứ ba": 3,
    "thu ba": 3,
    "số ba": 3,
    "so ba": 3,
    "thứ tư": 4,
    "thu tu": 4,
    "số bốn": 4,
    "so bon": 4,
    "số tư": 4,
    "so tu": 4,
    "thứ năm": 5,
    "thu nam": 5,
    "số năm": 5,
    "so nam": 5,
    "thứ sáu": 6,
    "thu sau": 6,
    "số sáu": 6,
    "so sau": 6,
    "thứ bảy": 7,
    "thu bay": 7,
    "số bảy": 7,
    "so bay": 7,
    "thứ tám": 8,
    "thu tam": 8,
    "số tám": 8,
    "so tam": 8,
}
_CHOICE_ORDINAL_PREFIX = re.compile(
    r"^(?:(?:chọn|chon|lựa chọn|lua chon|phương án|phuong an|mục|muc|cái|cai|đáp án|dap an|ý|y) )?"
)


def _safe_phrase(text: str, phrase: str, code: str | None) -> bool:
    phrase_can = canonical(phrase)
    phrase_fold = fold(phrase)
    if (
        code == "MAT"
        and ("mắt" in phrase_can or "mat" in phrase_fold.split())
        and eye_ambiguity(text)
    ):
        return False
    return not (
        code == "NHI"
        and ("nhi" in phrase_can.split() or "nhi" in fold(text).split())
        and nhi_ambiguity(text)
    )


def _safe_for_route(text: str, phrase: str, route: "PolicyItem") -> bool:
    codes = {route.code} if route.code else set(route.choices.values())
    phrase_can = canonical(phrase)
    phrase_fold = fold(phrase)
    if (
        "MAT" in codes
        and ("mắt" in phrase_can or "mat" in phrase_fold.split())
        and eye_ambiguity(text)
    ):
        return False
    return not (
        "NHI" in codes
        and ("nhi" in phrase_can.split() or "nhi" in fold(text).split())
        and nhi_ambiguity(text)
    )


def _contains_span(
    haystack_words: list[str], needle_words: list[str]
) -> list[tuple[int, int]]:
    size = len(needle_words)
    if not size or size > len(haystack_words):
        return []
    return [
        (i, i + size)
        for i in range(len(haystack_words) - size + 1)
        if haystack_words[i : i + size] == needle_words
    ]


class PolicyItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    phrases: list[str] = Field(min_length=1, max_length=50)
    code: str | None = None
    question: str | None = Field(default=None, max_length=400)
    choices: dict[str, str] = Field(default_factory=dict)
    source_ref: str = Field(min_length=8, max_length=500)

    @model_validator(mode="after")
    def content(self):
        if any(not canonical(p) or len(p) > 300 for p in self.phrases):
            raise ValueError("Invalid reviewed phrases")
        if len({canonical(p) for p in self.phrases}) != len(self.phrases):
            raise ValueError("Duplicate reviewed phrase")
        if self.code:
            if self.code not in NAMES or self.question or self.choices:
                raise ValueError("Invalid direct route")
        elif not self.question or not 2 <= len(self.choices) <= 8:
            raise ValueError("A clarification needs approved choices")
        if any(
            not canonical(k) or len(k) > 200 or v not in NAMES
            for k, v in self.choices.items()
        ):
            raise ValueError("Invalid reviewed choices")
        if len({canonical(k) for k in self.choices}) != len(self.choices):
            raise ValueError("Duplicate reviewed choices")
        return self

    def resolve_choice(self, text: str) -> tuple[str, str] | None:
        raw = canonical(text)
        if not raw:
            return None
        # 1. Exact accent-preserving match first (allows choices that contain "không").
        for choice, code in self.choices.items():
            if raw == canonical(choice):
                return (choice, code) if _safe_phrase(text, choice, code) else None
        if _OUT_OF_CATALOG.search(fold(text)):
            return None
        # 2. Numeric or ordinal selection against reviewed choice ordering.
        folded = fold(text)
        items = list(self.choices.items())
        if not _NEGATION_BEFORE.search(raw) and not _DISJUNCTION.search(raw):
            num = _CHOICE_NUMBER.match(folded)
            if num:
                idx = int(num.group(1)) - 1
                return items[idx] if 0 <= idx < len(items) else None
            ord_tail = _CHOICE_ORDINAL_PREFIX.sub("", raw, count=1).strip()
            ord_tail_fold = _CHOICE_ORDINAL_PREFIX.sub("", folded, count=1).strip()
            for candidate in (ord_tail, ord_tail_fold):
                if candidate in _ORDINAL_MAP:
                    idx = _ORDINAL_MAP[candidate] - 1
                    return items[idx] if 0 <= idx < len(items) else None
        # 3. Safe exact folded match (unique code + ambiguity guards).
        if not _DISJUNCTION.search(raw):
            folded_hits = [
                (choice, code)
                for choice, code in items
                if folded == fold(choice) and _safe_phrase(text, choice, code)
            ]
            if len({code for _, code in folded_hits}) == 1:
                return folded_hits[0]
            if len(folded_hits) > 1:
                return None
        # 4. Safe wrapper-trimmed match without negation or outside disjunction.
        stripped = _CHOICE_SUFFIX.sub("", raw).strip()
        prefix_match = _CHOICE_PREFIX.match(stripped)
        if prefix_match:
            stripped = stripped[prefix_match.end() :].strip()
        if (
            stripped
            and stripped != raw
            and not _NEGATION_BEFORE.search(raw[: max(0, raw.find(stripped))].strip())
        ):
            for choice, code in items:
                if stripped == canonical(choice):
                    return (choice, code) if _safe_phrase(text, choice, code) else None
            if not _DISJUNCTION.search(stripped):
                stripped_fold = fold(stripped)
                hits = [
                    (choice, code)
                    for choice, code in items
                    if stripped_fold == fold(choice)
                    and _safe_phrase(text, choice, code)
                ]
                if len({code for _, code in hits}) == 1:
                    return hits[0]
        return None

    def match_choice(self, text: str) -> str | None:
        resolved = self.resolve_choice(text)
        return resolved[1] if resolved else None


class NavigationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["navigation-v1"] = "navigation-v1"
    version: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
    facility_code: str = Field(min_length=1)
    decision: Literal["APPROVED", "DRAFT"]
    review_kind: Literal["HUMAN_REVIEW", "GROUP_AUTHORED_UNVALIDATED"] = "HUMAN_REVIEW"
    clinically_validated: bool = False
    reviewer_id: UUID | None = None
    reviewed_at: AwareDatetime | None = None
    valid_from: AwareDatetime
    valid_to: AwareDatetime
    routes: list[PolicyItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique(self):
        if self.decision == "DRAFT":
            if (
                self.reviewer_id
                or self.reviewed_at
                or self.clinically_validated
                or self.review_kind != "GROUP_AUTHORED_UNVALIDATED"
            ):
                raise ValueError("Draft policy cannot claim human or clinical approval")
        elif (
            not self.reviewer_id
            or not self.reviewed_at
            or self.review_kind != "HUMAN_REVIEW"
        ):
            raise ValueError("Approved policy requires recorded human review")
        if (
            self.reviewed_at and self.reviewed_at > self.valid_from
        ) or self.valid_from >= self.valid_to:
            raise ValueError("Invalid policy dates")
        ids = [r.id for r in self.routes]
        phrases = [canonical(p) for r in self.routes for p in r.phrases]
        if len(ids) != len(set(ids)) or len(phrases) != len(set(phrases)):
            raise ValueError("Overlapping reviewed navigation routes")
        return self

    def current(self, at, facility):
        return self.facility_code == facility and self.valid_from <= at < self.valid_to

    def route(self, text):
        raw = canonical(text)
        if not raw:
            return None
        # 1. Exact accent-preserving phrase match.
        for r in self.routes:
            for p in r.phrases:
                if raw == canonical(p):
                    return r if _safe_for_route(text, p, r) else None
        if _OUT_OF_CATALOG.search(fold(text)):
            return None
        # 2. Unique exact unaccented match with eye/nhi ambiguity guards.
        folded = fold(text)
        exact_folded = []
        for r in self.routes:
            if any(
                folded == fold(p) and _safe_for_route(text, p, r) for p in r.phrases
            ):
                exact_folded.append(r)
        if len(exact_folded) == 1:
            return exact_folded[0]
        if len(exact_folded) > 1:
            return None
        # 3. Word-boundary containment for multi-word reviewed phrases only.
        raw_words = raw.split()
        folded_words = folded.split()
        matches: list[tuple[int, int, bool, PolicyItem]] = []
        for r in self.routes:
            for p in r.phrases:
                p_can = canonical(p)
                p_words = p_can.split()
                if len(p_words) < 2 or not _safe_for_route(text, p, r):
                    continue
                found_exact = _contains_span(raw_words, p_words)
                if found_exact:
                    for start, end in found_exact:
                        before = " ".join(raw_words[:start])
                        if _NEGATION_BEFORE.search(before):
                            continue
                        matches.append((start, end, True, r))
                    continue
                p_fold_words = fold(p).split()
                for start, end in _contains_span(folded_words, p_fold_words):
                    before = " ".join(raw_words[:start])
                    if _NEGATION_BEFORE.search(before):
                        continue
                    matches.append((start, end, False, r))
        if not matches:
            return None
        # Reject disjunctions ("hay"/"hoặc") outside the matched reviewed phrase span.
        kept = [
            m
            for m in matches
            if not any(
                a <= m[0]
                and b >= m[1]
                and (a < m[0] or b > m[1] or (pref and not m[2]))
                for a, b, pref, _ in matches
            )
        ]
        if not kept:
            return None
        route_ids = {m[3].id for m in kept}
        if len(route_ids) != 1:
            return None
        covered = set()
        for start, end, _, _ in kept:
            covered.update(range(start, end))
        outside_words = [w for idx, w in enumerate(raw_words) if idx not in covered]
        if _DISJUNCTION.search(" ".join(outside_words)):
            return None
        return kept[0][3]


class PolicyLoader:
    def __init__(
        self, path: Path, checksum: str, facility: str, *, allow_research=False
    ):
        self.path, self.checksum, self.facility = path, checksum, facility
        self.allow_research = allow_research

    def __call__(self, at: datetime):
        # Check each turn so withdrawing/changing the reviewed package stops its use.
        try:
            raw = self.path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != self.checksum:
                return None
            policy = NavigationPolicy.model_validate_json(raw)
            if policy.decision == "DRAFT" and not self.allow_research:
                return None
            return policy if policy.current(at, self.facility) else None
        except (OSError, ValueError):
            return None
