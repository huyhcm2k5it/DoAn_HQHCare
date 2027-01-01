"""Versioned SVM 2 features shared by offline training and live prediction."""

import re
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.nlu.accents import RestoreAccents
from app.nlu.departments import NAMES
from app.nlu.features import fold_accents, normalize

LABELS = sorted([*NAMES, "ASK_MORE", "OUT_OF_SCOPE"])
# Only remove complete, accent-preserving scheduling prefixes.
_PREFIX = re.compile(
    r"^(?:(?:tôi|mình|em) )?(?:(?:muốn|cần) )?"
    r"(?:(?:tìm|đặt) lịch |xin (?:đăng ký |hẹn )?|cho (?:tôi|mình|em) "
    r"(?:xin )?(?:đăng ký |đặt lịch )?)"
)


def prepare(text):
    text = normalize(text)
    # Preserve short medical nouns such as 'tim' and 'nội' unchanged.
    return _PREFIX.sub("", text, count=1).strip() or text


def restored(texts, accents):
    restorer = RestoreAccents()
    restorer.phrases_ = accents
    return restorer.transform([prepare(t) for t in texts])


def features(texts, accents, center, encode):
    x = np.asarray(encode(restored(texts, accents)), dtype=float)
    if x.shape != (len(texts), 384) or not np.isfinite(x).all():
        raise ValueError("Invalid shared encoder features")
    if not np.allclose(np.linalg.norm(x, axis=1), 1, atol=1e-4):
        raise ValueError("Expected normalized shared encoder vectors")
    x = x - np.asarray(center)
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return np.divide(x, norms, out=np.zeros_like(x), where=norms > 1e-12)


class SpecialtyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    schema_version: Literal["svm2-v3"] = "svm2-v3"
    encoder: str
    labels: list[str]
    weights: list[list[FiniteFloat]]
    bias: list[FiniteFloat]
    center: list[FiniteFloat]
    accents: dict[str, str]
    c: FiniteFloat = Field(gt=0)
    minimum: FiniteFloat = Field(ge=0)
    margin: FiniteFloat = Field(gt=0)
    dataset: str = Field(pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def shapes(self):
        if self.labels != LABELS or len(self.center) != 384:
            raise ValueError("Invalid specialty labels or center")
        if len(self.weights) != len(LABELS) or len(self.bias) != len(LABELS):
            raise ValueError("Invalid specialty classifier shape")
        if any(len(w) != 384 for w in self.weights) or not self.encoder:
            raise ValueError("Invalid specialty weights or encoder")
        if len(self.accents) > 50000 or any(
            not k or len(k) > 160 or len(v) > 160 or fold_accents(v) != k
            for k, v in self.accents.items()
        ):
            raise ValueError("Invalid accent restoration dictionary")
        return self

    def scores(self, texts, encode):
        return (
            features(texts, self.accents, self.center, encode)
            @ np.array(self.weights).T
            + self.bias
        )

    def predict(self, texts, encode):
        x = features(texts, self.accents, self.center, encode)
        scores = x @ np.array(self.weights).T + self.bias
        order = np.argsort(scores, axis=1)
        return [
            self.labels[int(o[-1])]
            if np.linalg.norm(vec) > 1e-8
            and row[o[-1]] > 0
            and row[o[-1]] >= self.minimum
            and row[o[-1]] - row[o[-2]] >= self.margin
            else "ASK_MORE"
            for row, o, vec in zip(scores, order, x, strict=True)
        ]
