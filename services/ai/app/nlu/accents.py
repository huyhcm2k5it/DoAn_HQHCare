"""Restore accents for ASCII intent queries using phrases seen during training."""

import re
from collections import Counter, defaultdict

from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.utils.validation import check_is_fitted

from .features import fold_accents, normalize

# Keep punctuation, numeric values and codes such as 300k and 17h intact.
_WORDS = re.compile(r"\b[^\W\d_]+(?: [^\W\d_]+)*\b")
_MAX_WORDS = 3


class RestoreAccents(TransformerMixin, BaseEstimator):
    """Learn preferred spellings without labels or an external dictionary."""

    def fit(self, X, y=None):
        counts = defaultdict(Counter)
        for text in X:
            text = normalize(text)
            if text.isascii():
                continue
            for segment in _WORDS.findall(text):
                words = segment.split()
                for i in range(len(words)):
                    for size in range(1, min(_MAX_WORDS, len(words) - i) + 1):
                        phrase = " ".join(words[i : i + size])
                        counts[fold_accents(phrase)][phrase] += 1

        self.phrases_ = {}
        for key, variants in counts.items():
            top = variants.most_common(2)
            if len(top) == 1 or top[0][1] > top[1][1]:
                self.phrases_[key] = top[0][0]
        return self

    def _restore(self, match):
        words = match.group().split()
        result = []
        i = 0
        while i < len(words):
            # Prefer longer contexts, e.g. "tăng giá" versus "tầng hai".
            for size in range(min(_MAX_WORDS, len(words) - i), 0, -1):
                key = " ".join(words[i : i + size])
                if key in self.phrases_:
                    result.append(self.phrases_[key])
                    i += size
                    break
            else:
                result.append(words[i])
                i += 1
        return " ".join(result)

    def transform(self, X):
        check_is_fitted(self, "phrases_")
        return [
            _WORDS.sub(self._restore, text) if text.isascii() else text
            for text in map(normalize, X)
        ]
