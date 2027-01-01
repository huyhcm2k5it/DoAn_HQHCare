"""Optional specialty suggestions with backward-compatible v2 and expanded v3."""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from uuid import UUID

from app.clients.catalog import Department
from app.nlu.departments import canonical, dictionary, fold, verified_department
from app.schemas import Slots


@dataclass(frozen=True)
class SpecialtyDecision:
    status: str
    candidate_code: str | None = None


@dataclass(frozen=True)
class Specialty:
    phrases: frozenset[str] = frozenset()
    classifier: Callable[[str], str] | None = None
    expanded: bool = False
    symptoms_enabled: bool = False
    policy_loader: Callable | None = None
    release: str = ""

    def classify(self, text):
        if not self.classifier:
            return "UNAVAILABLE"
        try:
            return self.classifier(text)
        except (ValueError, RuntimeError, ImportError, OSError, KeyError, TypeError):
            return "UNAVAILABLE"

    def decide(self, text):
        if re.search(
            r"\b(?:da lieu|rang ham mat|rang mieng|nha khoa|san phu|phu khoa|san khoa)\b",
            fold(text),
        ):
            return SpecialtyDecision("OUT_OF_SCOPE")
        code = self.classify(text)
        if code in ("ASK_MORE", "?"):
            return SpecialtyDecision("CLARIFY")
        if code == "OUT_OF_SCOPE":
            return SpecialtyDecision("OUT_OF_SCOPE")
        if code == "UNAVAILABLE":
            return SpecialtyDecision("UNAVAILABLE")
        from app.nlu.departments import NAMES

        return (
            SpecialtyDecision("SUGGEST", code)
            if code in NAMES
            else SpecialtyDecision("CLARIFY")
        )

    def suggest(
        self, text: str, slots: Slots, departments: Iterable[Department]
    ) -> Department | None:
        if (
            slots.department_id
            or slots.specialty
            or (not self.expanded and text.strip().casefold() not in self.phrases)
        ):
            return None
        if self.expanded:
            from app.dialogue.specialty_navigation import alias_request

            if not alias_request(text):
                return None
        code = dictionary(text)
        if code:
            return verified_department(code, departments)
        if not self.classifier:
            return None
        try:
            return verified_department(self.decide(text).candidate_code, departments)
        except (ValueError, RuntimeError, ImportError, OSError, KeyError, TypeError):
            return None

    @classmethod
    def from_model(cls, model, encode, version, phrases):
        from training.train_specialty import predict

        return cls(
            frozenset(s.strip().casefold() for s in phrases),
            lambda s: predict(model, encode, [s], version)[0],
        )


def affirmative(text: str) -> bool:
    words = fold(text)
    if words in {"dung", "dung roi"}:
        return canonical(text).split()[0] == "đúng"
    return words in {"co", "dong y", "vang", "ok", "xac nhan"}


def confirm(
    text: str, pending: UUID, departments: Iterable[Department]
) -> Department | None:
    if not affirmative(text):
        return None
    items = list(departments)
    for d in items:
        if d.id == pending and d.status == "ACTIVE":
            return verified_department(d.code, items)
    return None
