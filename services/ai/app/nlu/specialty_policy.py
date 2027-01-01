"""Reviewed navigation content. The application ships no approved clinical routes."""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.nlu.departments import NAMES, canonical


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


class NavigationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["navigation-v1"] = "navigation-v1"
    version: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
    facility_code: str = Field(min_length=1)
    decision: Literal["APPROVED"]
    reviewer_id: UUID
    reviewed_at: AwareDatetime
    valid_from: AwareDatetime
    valid_to: AwareDatetime
    routes: list[PolicyItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique(self):
        if self.reviewed_at > self.valid_from or self.valid_from >= self.valid_to:
            raise ValueError("Invalid policy dates")
        ids = [r.id for r in self.routes]
        phrases = [canonical(p) for r in self.routes for p in r.phrases]
        if len(ids) != len(set(ids)) or len(phrases) != len(set(phrases)):
            raise ValueError("Overlapping reviewed navigation routes")
        return self

    def current(self, at, facility):
        return self.facility_code == facility and self.valid_from <= at < self.valid_to

    def route(self, text):
        return next(
            (r for r in self.routes if canonical(text) in map(canonical, r.phrases)),
            None,
        )


class PolicyLoader:
    def __init__(self, path: Path, checksum: str, facility: str):
        self.path, self.checksum, self.facility = path, checksum, facility

    def __call__(self, at: datetime):
        # Check each turn so withdrawing/changing the reviewed package stops its use.
        try:
            raw = self.path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != self.checksum:
                return None
            policy = NavigationPolicy.model_validate_json(raw)
            return policy if policy.current(at, self.facility) else None
        except (OSError, ValueError):
            return None
