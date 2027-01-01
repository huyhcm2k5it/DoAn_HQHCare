"""Versioned SVM 2 features shared by offline training and live prediction."""

import re

import numpy as np

from app.nlu.accents import RestoreAccents
from app.nlu.departments import NAMES
from app.nlu.features import normalize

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
