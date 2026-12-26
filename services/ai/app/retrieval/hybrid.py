"""Reciprocal rank fusion over the two FAQ indexes from one release."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from app.retrieval.faq import (
    BM25Index,
    FAQVersion,
    Hit,
    RankedChunk,
    Ranking,
    VersionKey,
)
from app.retrieval.minilm import MiniLMIndex
from app.retrieval.scoring import rrf_scores


def _identities(documents: Iterable[VersionKey]) -> set:
    return {
        (doc.version_id, doc.faq_code, doc.facility_code, doc.content_sha256)
        for doc in documents
    }


@dataclass(frozen=True)
class HybridIndex:
    bm25: BM25Index
    minilm: MiniLMIndex
    k: int = 60

    def __post_init__(self) -> None:
        if isinstance(self.k, bool) or not isinstance(self.k, int) or self.k <= 0:
            raise ValueError("RRF k must be a positive integer")
        if self.bm25.faq_version != self.minilm.faq_version:
            raise ValueError("FAQ release mismatch")
        if _identities(self.bm25.documents) != _identities(self.minilm.documents):
            raise ValueError("FAQ index contents mismatch")

    @property
    def faq_version(self) -> str:
        return self.bm25.faq_version

    def rank(
        self,
        query: str,
        *,
        facility: str,
        at: datetime,
        current: Iterable[FAQVersion] | None,
    ) -> Ranking:
        # Both methods must see the same versions even for a one-shot iterator.
        snapshot = None if current is None else tuple(current)
        semantic = self.minilm.rank(query, facility=facility, at=at, current=snapshot)
        if semantic.status != "RANKED":
            # MiniLM ranks every eligible FAQ. An error must not become a BM25 win.
            return semantic

        chunks = []
        for part in semantic.chunks:
            lexical = self.bm25.rank(
                query[part.start : part.end], facility=facility, at=at, current=snapshot
            )
            if lexical.status == "DATA_UNAVAILABLE":
                return lexical
            versions = {hit.version.faq_code: hit.version for hit in part.hits}
            scores = rrf_scores(
                (hit.version.faq_code for hit in lexical.hits),
                ((hit.version.faq_code, hit.score) for hit in part.hits),
                self.k,
            )
            fused = Ranking.from_hits(
                Hit(versions[s.code], s.score, cosine=s.cosine) for s in scores
            )
            chunks.append(RankedChunk(part.start, part.end, fused.hits))
        return Ranking.from_chunks(chunks)
