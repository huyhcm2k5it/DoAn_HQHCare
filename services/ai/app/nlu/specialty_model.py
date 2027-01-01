"""Versioned SVM 2 features shared by offline training and live prediction."""

import re
from collections import Counter, defaultdict
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.nlu.accents import RestoreAccents
from app.nlu.departments import NAMES
from app.nlu.features import fold_accents, normalize

PREPROCESSING_VERSION = "svm2-r3-v1"
LEGACY_PREPROCESSING = "svm2-legacy-v3"

LABELS = sorted([*NAMES, "ASK_MORE", "OUT_OF_SCOPE"])
_WORDS = re.compile(r"\b[^\W\d_]+(?: [^\W\d_]+)*\b")
# Never restore ambiguous standalone 1-grams in SVM 2 (e.g. "mat" -> "mắt"
# corrupts "túi mật", "đường mật", "gan mật"; "mau" -> "máu" corrupts "mẫu giáo").
# Multi-word (2-3 gram) phrases still disambiguate contexts such as "khám mắt".
AMBIGUOUS_UNIGRAMS = frozenset(
    {
        "mat",
        "mau",
        "ho",
        "tai",
        "da",
        "co",
        "dang",
        "ky",
        "that",
        "xa",
        "trong",
        "thanh",
        "sua",
        "tim",
        "nhi",
        "noi",
        "do",
        "mo",
        "dau",
    }
)
# Only remove complete scheduling/question prefixes (accented or unaccented).
# Preserves medical nouns such as 'tim', 'nội', 'mắt', 'nhi', 'tim cho bé', and negation.
_SEARCH_PLACE = (
    r"(?:tìm|tim) (?:lịch|lich|nơi|noi|chỗ|cho"
    r"(?=\s+(?:khám|kham|kiểm tra|kiem tra|đo|do|tư vấn|tu van|tái khám|tai kham|"
    r"siêu âm|sieu am|đánh giá|danh gia|xem|đọc|doc)\b))"
)
_BOOK_ACTION = (
    rf"(?:{_SEARCH_PLACE} "
    r"|(?:đặt|dat) (?:lịch|lich|hẹn|hen) "
    r"|(?:đăng ký|dang ky) "
    r"|xin (?:đăng ký|dang ky|đặt lịch|dat lich|lịch|lich|hẹn|hen) "
    r"|(?:hỏi|hoi)(?: (?:về|ve))? "
    r"|hẹn |hen )"
)
_PREFIX = re.compile(
    rf"^(?:"
    rf"(?:cho|giúp|giup) (?:tôi|toi|mình|minh|em) "
    rf"(?=(?:xin|hỏi|hoi|đặt|dat|đăng ký|dang ky|tìm|tim|khám|kham|kiểm tra|kiem tra|"
    rf"đo|do|tư vấn|tu van|tái khám|tai kham|siêu âm|sieu am|đánh giá|danh gia|hẹn|hen)\b)"
    rf"(?:(?:xin )?(?:đăng ký|dang ky|đặt lịch|dat lich|tìm lịch|tim lich|lịch|lich|hẹn|hen) "
    rf"|(?:hỏi|hoi)(?: (?:về|ve))? )?"
    rf"|(?:tôi|toi|mình|minh|em) (?:(?:đang|dang) )?(?:bị|bi) "
    rf"|(?:tôi|toi|mình|minh|em) (?:(?:muốn|muon|cần|can) )?{_BOOK_ACTION}"
    rf"|(?:muốn|muon|cần|can) (?:đăng ký|dang ky|đặt lịch|dat lich|tìm lịch|tim lich|hẹn|hen) "
    rf"|{_BOOK_ACTION}"
    rf")"
)


def prepare(text):
    text = normalize(text)
    # Preserve short medical nouns such as 'tim', 'nội', 'mắt', and 'nhi' unchanged.
    return _PREFIX.sub("", text, count=1).strip() or text


def fit_accents(texts):
    """Learn 2-3 word phrases plus non-ambiguous 1-grams from accented training texts."""
    counts = defaultdict(Counter)
    for text in texts:
        text = normalize(text)
        if text.isascii():
            continue
        for segment in _WORDS.findall(text):
            words = segment.split()
            for i in range(len(words)):
                for size in range(1, min(3, len(words) - i) + 1):
                    phrase = " ".join(words[i : i + size])
                    key = fold_accents(phrase)
                    if size == 1 and key in AMBIGUOUS_UNIGRAMS:
                        continue
                    counts[key][phrase] += 1
    result = {}
    for key, variants in counts.items():
        top = variants.most_common(2)
        if len(top) == 1 or top[0][1] > top[1][1]:
            result[key] = top[0][0]
    return result


def restored(texts, accents):
    restorer = RestoreAccents()
    restorer.phrases_ = {
        k: v for k, v in accents.items() if " " in k or k not in AMBIGUOUS_UNIGRAMS
    }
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
    preprocessing_version: Literal["svm2-legacy-v3", "svm2-r3-v1"] = (
        LEGACY_PREPROCESSING
    )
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

    def vectors(self, texts, encode):
        if self.preprocessing_version == LEGACY_PREPROCESSING:
            from app.nlu.specialty_legacy import features as legacy_features

            return legacy_features(texts, self.accents, self.center, encode)
        return features(texts, self.accents, self.center, encode)

    def scores(self, texts, encode):
        return self.vectors(texts, encode) @ np.array(self.weights).T + self.bias

    def predict(self, texts, encode):
        x = self.vectors(texts, encode)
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
