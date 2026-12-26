"""Cosine ranking for approved FAQ versions with the shared local MiniLM."""

from collections.abc import Iterable
from datetime import datetime
from typing import Literal, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.ml import encoder
from app.retrieval.chunking import QueryTooLong, query_spans
from app.retrieval.faq import (
    FAQIndex,
    FAQVersion,
    Hit,
    RankedChunk,
    Ranking,
    Text,
    VersionKey,
    approved_versions,
    tokens,
)
from app.retrieval.scoring import cosine_scores


class EncoderSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: Text
    revision: Text
    embedding_dimension: int
    max_sequence_length: int = Field(gt=0)
    normalize_embeddings: Literal[True]
    device: Literal["cpu"]

    @classmethod
    def local(cls) -> Self:
        return cls.model_validate_json(encoder.CONFIG_PATH.read_bytes())


class VectorDocument(VersionKey):
    embedding: tuple[FiniteFloat, ...] = Field(
        min_length=encoder.DIMENSION, max_length=encoder.DIMENSION
    )

    @model_validator(mode="after")
    def check_norm(self) -> Self:
        if not np.isclose(np.linalg.norm(self.embedding), 1.0, atol=1e-4, rtol=0):
            raise ValueError("Expected an L2-normalized FAQ vector")
        return self


class MiniLMIndex(FAQIndex[VectorDocument]):
    format_version: Literal["faq-minilm-v1"]
    preprocessing: Literal["nfc-casefold-space-question-answer-v1"]
    model: EncoderSpec

    @model_validator(mode="after")
    def check_encoder(self) -> Self:
        if (
            self.model.embedding_dimension != encoder.DIMENSION
            or self.model != EncoderSpec.local()
        ):
            raise ValueError("MiniLM configuration mismatch")
        return self

    @classmethod
    def build(cls, faq_version: str, versions: Iterable[FAQVersion]) -> Self:
        model = EncoderSpec.local()
        rows = approved_versions(versions)
        texts = [v.search_text for v in rows]
        for row, length in zip(rows, encoder.token_lengths(texts), strict=True):
            if length > model.max_sequence_length:
                raise ValueError(f"FAQ {row.faq_code} exceeds the MiniLM token limit")
        vectors = encoder.encode(texts)
        return cls(
            faq_version=faq_version,
            format_version="faq-minilm-v1",
            preprocessing="nfc-casefold-space-question-answer-v1",
            model=model,
            documents=tuple(
                VectorDocument.with_features(row, embedding=tuple(vector))
                for row, vector in zip(rows, vectors, strict=True)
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
        if not active or not tokens(query):
            return Ranking("NO_MATCH")

        try:
            spans = query_spans(query, self.model.max_sequence_length)
            vectors = encoder.encode([query[start:end] for start, end in spans])
        except QueryTooLong:
            return Ranking("QUERY_TOO_LONG")
        except (ImportError, OSError, RuntimeError, ValueError):
            # Never substitute BM25 results during a MiniLM evaluation.
            return Ranking("ENCODER_UNAVAILABLE")

        matrix = np.asarray(
            [self._by_version[v.version_id].embedding for v in active.values()],
            dtype=np.float32,
        )
        scores = cosine_scores(vectors, matrix)
        chunks = []
        for (start, end), row in zip(spans, scores, strict=True):
            ranked = Ranking.from_hits(
                Hit(version, float(score))
                for version, score in zip(active.values(), row, strict=True)
            )
            chunks.append(RankedChunk(start, end, ranked.hits))
        return Ranking.from_chunks(chunks)
