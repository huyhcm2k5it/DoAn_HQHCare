"""FAQ ranking only. The caller supplies a fresh source snapshot per lookup."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from typing import Annotated, Generic, Literal, Self, TypeVar
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.nlu.features import normalize
from app.retrieval.scoring import bm25_scores

Text = Annotated[str, Field(pattern=r"\S")]

BM25_PARAMETERS = {"k1": 1.2, "b": 0.25}


class FAQVersion(BaseModel):
    """Projection of FAQ entries and versions, excluding evaluation data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    faq_code: Text
    version_id: UUID
    facility_code: Text
    question: Text
    answer: Text
    source_ref: Text
    status: Literal["DRAFT", "APPROVED", "REVOKED"]
    approved_by: UUID | None = None
    approved_at: AwareDatetime | None = None
    valid_from: AwareDatetime
    valid_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_version(self) -> Self:
        if self.valid_to is not None and self.valid_from >= self.valid_to:
            raise ValueError("Invalid FAQ validity interval")
        if self.status == "APPROVED" and (
            self.approved_by is None or self.approved_at is None
        ):
            raise ValueError("Approved FAQs need reviewer and approval time")
        return self

    def eligible(self, facility: str, at: datetime) -> bool:
        return (
            self.facility_code == facility
            and self.status == "APPROVED"
            and self.approved_at is not None
            and self.approved_at <= at
            and self.valid_from <= at
            and (self.valid_to is None or at < self.valid_to)
        )

    def content_hash(self) -> str:
        # An approval of a successor can shorten valid_to without changing content.
        fields = [
            self.faq_code,
            self.facility_code,
            self.question,
            self.answer,
            self.source_ref,
        ]
        return hashlib.sha256(
            json.dumps(fields, ensure_ascii=False).encode()
        ).hexdigest()

    @property
    def search_text(self) -> str:
        return self.question + "\n" + self.answer


def approved_versions(versions: Iterable[FAQVersion]) -> list[FAQVersion]:
    # Include scheduled approvals. Eligibility is rechecked for every lookup.
    return sorted(
        (v for v in versions if v.status == "APPROVED"),
        key=lambda v: (v.faq_code, v.version_id),
    )


def tokens(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"\w+|[<>]=?|[=₫$%]", normalize(text)))


class VersionKey(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    faq_code: Text
    version_id: UUID
    facility_code: Text
    content_sha256: str = Field(pattern="^[a-f0-9]{64}$")

    @classmethod
    def with_features(cls, version: FAQVersion, **features) -> Self:
        return cls(
            faq_code=version.faq_code,
            version_id=version.version_id,
            facility_code=version.facility_code,
            content_sha256=version.content_hash(),
            **features,
        )


class IndexedVersion(VersionKey):
    terms: tuple[Text, ...] = Field(min_length=1)

    @classmethod
    def from_version(cls, version: FAQVersion) -> Self:
        return cls.with_features(version, terms=tokens(version.search_text))

    @cached_property
    def frequencies(self) -> Counter[str]:
        return Counter(self.terms)


@dataclass(frozen=True)
class Hit:
    version: FAQVersion
    score: float
    # Hybrid rank alone cannot distinguish strong from weak semantic matches.
    cosine: float | None = None


@dataclass(frozen=True)
class FAQTopic:
    faq_code: str
    version_id: UUID
    question: str


@dataclass(frozen=True)
class FAQContext:
    facility: str
    faq_version: str
    topics: tuple[FAQTopic, ...]


@dataclass(frozen=True)
class FAQResult:
    status: Literal[
        "ANSWER",
        "CLARIFY",
        "NO_MATCH",
        "DATA_UNAVAILABLE",
        "ENCODER_UNAVAILABLE",
        "QUERY_TOO_LONG",
    ]
    answer: FAQVersion | None = None
    pending: FAQContext | None = None
    question: str | None = None


@dataclass(frozen=True)
class RankedChunk:
    """Offsets refer to the original query. No copy of the user text is retained."""

    start: int
    end: int
    hits: tuple[Hit, ...]


@dataclass(frozen=True)
class Ranking:
    """Candidates are not authorization to answer without a calibrated threshold."""

    status: Literal[
        "RANKED",
        "NO_MATCH",
        "DATA_UNAVAILABLE",
        "ENCODER_UNAVAILABLE",
        "QUERY_TOO_LONG",
    ]
    hits: tuple[Hit, ...] = ()
    chunks: tuple[RankedChunk, ...] = ()

    @classmethod
    def from_hits(cls, hits: Iterable[Hit]) -> Self:
        ordered = sorted(hits, key=lambda hit: (-hit.score, hit.version.faq_code))
        return cls("RANKED", tuple(ordered)) if ordered else cls("NO_MATCH")

    @classmethod
    def from_chunks(cls, chunks: Iterable[RankedChunk]) -> Self:
        parts = tuple(chunks)
        best: dict[str, Hit] = {}
        for part in parts:
            for hit in part.hits:
                code = hit.version.faq_code
                if code not in best or hit.score > best[code].score:
                    best[code] = hit
        merged = cls.from_hits(best.values())
        return cls(merged.status, merged.hits, parts)


Document = TypeVar("Document", bound=VersionKey)


class FAQIndex(BaseModel, Generic[Document]):
    model_config = ConfigDict(extra="forbid", frozen=True)

    faq_version: Text
    documents: tuple[Document, ...] = Field(min_length=1)

    @cached_property
    def _by_version(self) -> dict[UUID, Document]:
        return {doc.version_id: doc for doc in self.documents}

    @model_validator(mode="after")
    def distinct_versions(self) -> Self:
        if len(self._by_version) != len(self.documents):
            raise ValueError("Duplicate indexed FAQ version")
        return self

    @classmethod
    def load(cls, payload: bytes, *, expected_version: str) -> Self:
        index = cls.model_validate_json(payload)
        if index.faq_version != expected_version:
            raise ValueError("FAQ release mismatch")
        return index

    def _eligible(
        self,
        *,
        facility: str,
        at: datetime,
        current: Iterable[FAQVersion] | None,
    ) -> dict[str, FAQVersion] | None:
        """None signals an unavailable source. An empty verified snapshot is valid."""
        if at.utcoffset() is None or not facility.strip():
            raise ValueError("Expected an aware timestamp and a facility code")
        if current is None:
            return None
        active = {}
        for version in current:
            if not version.eligible(facility, at):
                continue
            code = version.faq_code
            doc = self._by_version.get(version.version_id)
            if (
                code in active
                or doc is None
                or doc.faq_code != code
                or doc.facility_code != facility
                or doc.content_sha256 != version.content_hash()
            ):
                # Never silently substitute an obsolete version or rank a
                # partial snapshot when the publication and index disagree.
                return None
            active[code] = version
        return active


class BM25Index(FAQIndex[IndexedVersion]):
    format_version: Literal["faq-bm25-v1"]
    preprocessing: Literal["nfc-casefold-space-words-operators-v1"]
    k1: float = Field(default=1.2, gt=0, allow_inf_nan=False)
    b: float = Field(default=0.75, ge=0, le=1)

    @classmethod
    def build(cls, faq_version: str, versions: Iterable[FAQVersion]) -> Self:
        return cls(
            faq_version=faq_version,
            format_version="faq-bm25-v1",
            preprocessing="nfc-casefold-space-words-operators-v1",
            **BM25_PARAMETERS,
            documents=tuple(
                IndexedVersion.from_version(v) for v in approved_versions(versions)
            ),
        )

    def rank(
        self,
        query: str,
        *,
        facility: str,
        at: datetime,
        current: Iterable[FAQVersion] | None,
    ) -> Ranking:
        active = self._eligible(facility=facility, at=at, current=current)
        if active is None:
            return Ranking("DATA_UNAVAILABLE")
        terms = tokens(query)
        if not active or not terms:
            return Ranking("NO_MATCH")

        counts = {
            code: self._by_version[v.version_id].frequencies
            for code, v in active.items()
        }
        # Compute document frequencies only over eligible versions. Otherwise
        # unrelated facilities and revoked material can change the ranking.
        scores = bm25_scores(terms, counts, k1=self.k1, b=self.b)
        return Ranking.from_hits(Hit(active[s.code], s.score) for s in scores)
