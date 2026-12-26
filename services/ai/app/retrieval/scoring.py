"""Pure scoring functions. Only the caller knows which documents may be used."""

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Score:
    code: str
    score: float
    cosine: float | None = None


def bm25_scores(
    terms: Iterable[str], counts: dict[str, Counter[str]], *, k1: float, b: float
) -> Iterable[Score]:
    if not counts:
        return
    n = len(counts)
    average = sum(freq.total() for freq in counts.values()) / n
    idf = {}
    for term in sorted(set(terms)):
        df = sum(term in freq for freq in counts.values())
        if df:
            idf[term] = math.log1p((n - df + 0.5) / (df + 0.5))
    for code, freq in counts.items():
        length_factor = k1 * (1 - b + b * freq.total() / average)
        score = sum(
            weight * (k1 + 1) * freq[term] / (freq[term] + length_factor)
            for term, weight in idf.items()
            if term in freq
        )
        if score > 0:
            yield Score(code, score)


def cosine_scores(vectors: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    # Both inputs are unit vectors. Clip float32 rounding at the endpoints.
    return np.clip(vectors @ matrix.T, -1.0, 1.0)


def rrf_scores(
    lexical: Iterable[str], semantic: Iterable[tuple[str, float]], k: int
) -> Iterable[Score]:
    # MiniLM provides all eligible codes, BM25 only the lexical matches.
    weights = {code: 1 / (k + rank) for rank, code in enumerate(lexical, 1)}
    for rank, (code, cosine) in enumerate(semantic, 1):
        yield Score(code, 1 / (k + rank) + weights.get(code, 0.0), cosine)
