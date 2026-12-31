"""Make a FAQ decision using explicit, release-specific thresholds."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.response.templates import faq_clarification
from app.retrieval.faq import (
    BM25Index,
    FAQContext,
    FAQResult,
    FAQTopic,
    FAQVersion,
    Hit,
    Text,
)
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import MiniLMIndex
from app.retrieval.scoring import Score
from app.retrieval.vocabulary import normalize_query

Candidate = TypeVar("Candidate", Hit, Score)


class Thresholds(BaseModel):
    """No default scores. Evaluation must supply a candidate or a locked profile."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    method: Literal["bm25", "minilm", "hybrid"]
    faq_version: Text
    min_score: FiniteFloat
    min_gap: FiniteFloat = Field(gt=0)
    rrf_k: int | None = Field(default=None, gt=0)
    min_cosine: FiniteFloat | None = Field(default=None, ge=-1, le=1)
    require_agreement: bool = False
    vocabulary: Literal["vi-v1"] | None = None
    consensus: Literal["rank-margin-v1"] | None = None

    @model_validator(mode="after")
    def check_agreement(self):
        if self.require_agreement and (self.method != "hybrid" or not self.rrf_k):
            raise ValueError("Agreement requires a Hybrid profile with RRF k")
        if self.consensus and (
            self.method != "hybrid"
            or not self.rrf_k
            or self.min_cosine is None
            or self.require_agreement
        ):
            raise ValueError(
                "Margin consensus requires Hybrid without strict agreement"
            )
        return self

    def prepare_query(self, query: str) -> str:
        return normalize_query(query) if self.vocabulary else query

    def supports(self, hit: Hit | Score) -> bool:
        if hit.score < self.min_score:
            return False
        return self.min_cosine is None or (
            hit.cosine is not None and hit.cosine >= self.min_cosine
        )

    def candidates(self, hits: tuple[Candidate, ...]) -> list[Candidate]:
        """Apply the same evidence and gap requirements to each query span."""
        if not hits or not self.supports(hits[0]):
            return []
        close = [h for h in hits if hits[0].score - h.score < self.min_gap]
        if self.consensus and len(close) == 1:
            first = hits[0]
            # Compare the same two RRF finalists, not the top two of MiniLM.
            # A near semantic tie can persist even when both lists agree.
            shared = first.score >= 2 / (self.rrf_k + 1)
            if len(hits) == 1:
                return close if shared else []
            second = hits[1]
            if second.cosine is None:
                return []
            delta = first.cosine - second.cosine
            if shared and delta < 0.01:
                close.append(second)
            elif not shared:
                # Require at least the RRF score of two second places and
                # a lead of four first-to-second rank steps. The step
                # 1/(k+1) - 1/(k+2) changes nonlinearly with k.
                step = 1 / ((self.rrf_k + 1) * (self.rrf_k + 2))
                if (
                    first.score < 2 / (self.rrf_k + 2)
                    or first.score - second.score < 4 * step
                    or delta < 0.05
                ):
                    return []
        supported = [h for h in close if self.supports(h)]
        if len(close) > 1 and len(supported) < 2:
            # A close runner-up prevents an answer but lacks evidence to suggest it.
            return []
        # Only a shared first place reaches the maximum of two RRF contributions.
        # Disagreement may still produce a clarification, never a direct answer.
        if (
            self.require_agreement
            and len(supported) == 1
            and hits[0].score < 2 / (self.rrf_k + 1)
        ):
            return []
        return supported


@dataclass(frozen=True)
class FAQSearch:
    index: BM25Index | MiniLMIndex | HybridIndex
    thresholds: Thresholds

    def __post_init__(self) -> None:
        profile = self.thresholds
        expected = {"bm25": BM25Index, "minilm": MiniLMIndex, "hybrid": HybridIndex}
        if not isinstance(self.index, expected[profile.method]):
            raise TypeError("FAQ retrieval method mismatch")
        if self.index.faq_version != profile.faq_version:
            raise ValueError("FAQ release mismatch")
        if isinstance(self.index, HybridIndex):
            if profile.rrf_k != self.index.k or profile.min_cosine is None:
                raise ValueError("Hybrid requires matching RRF k and a cosine floor")
            if not 0 <= profile.min_score <= 2 / (self.index.k + 1):
                raise ValueError("Invalid RRF score threshold")
        elif profile.rrf_k is not None or profile.min_cosine is not None:
            raise ValueError("RRF options apply only to Hybrid")
        elif isinstance(self.index, MiniLMIndex) and not -1 <= profile.min_score <= 1:
            raise ValueError("Invalid cosine threshold")
        elif isinstance(self.index, BM25Index) and profile.min_score < 0:
            raise ValueError("Invalid BM25 score threshold")

    def ask(
        self,
        query: str,
        *,
        facility: str,
        at: datetime,
        current: Iterable[FAQVersion] | None,
        pending: FAQContext | None = None,
    ) -> FAQResult:
        """Supply pending only for a follow-up in the same conversation."""
        snapshot = None if current is None else tuple(current)
        ranking = self.index.rank(
            self.thresholds.prepare_query(query),
            facility=facility,
            at=at,
            current=snapshot,
        )
        if ranking.status != "RANKED":
            return FAQResult(ranking.status)

        choices = None
        if pending is not None:
            if (
                pending.facility != facility
                or pending.faq_version != self.index.faq_version
            ):
                return FAQResult("NO_MATCH")
            choices = {(t.faq_code, t.version_id) for t in pending.topics}
            active = {
                (v.faq_code, v.version_id)
                for v in snapshot or ()
                if v.eligible(facility, at)
            }
            # Never silently select the other topic after a withdrawal or switch.
            if not choices or not choices.issubset(active):
                return FAQResult("NO_MATCH")
        # Distinct questions can have very different scores. Compare candidates
        # within a span, then collect topics in the order they were asked.
        selected: dict[str, FAQVersion] = {}
        groups = [part.hits for part in ranking.chunks] or [ranking.hits]
        for hits in groups:
            if choices is not None:
                if (
                    hits[0].version.faq_code,
                    hits[0].version.version_id,
                ) not in choices:
                    continue
                hits = tuple(
                    h
                    for h in hits
                    if (h.version.faq_code, h.version.version_id) in choices
                )
            for hit in self.thresholds.candidates(hits):
                selected[hit.version.faq_code] = hit.version

        if not selected:
            return FAQResult("NO_MATCH")
        if len(selected) == 1:
            return FAQResult("ANSWER", answer=next(iter(selected.values())))

        topics = tuple(
            FAQTopic(v.faq_code, v.version_id, v.question) for v in selected.values()
        )
        return FAQResult(
            "CLARIFY",
            pending=FAQContext(facility, self.index.faq_version, topics),
            question=faq_clarification(topics),
        )
