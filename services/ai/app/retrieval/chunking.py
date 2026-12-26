"""Split long FAQ queries into contiguous character spans of the original text."""

import re
import unicodedata

from app.ml import encoder
from app.nlu.features import normalize

_SENTENCE_END = re.compile(r"(?:[.!?…]+(?=\s|$)|\n)\s*")
_WORD = re.compile(r"\S+")


class QueryTooLong(ValueError):
    """No nonempty span could be encoded without truncation."""


def _prefix_end(text: str, start: int, limit: int) -> int:
    # Token counts can change at a word boundary. Only keep tested prefixes.
    lo, hi = start, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if encoder.token_lengths([text[start:mid]])[0] <= limit:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _word_break(text: str, start: int, end: int) -> int:
    # A long unspaced word can itself exceed the token budget.
    while start < end < len(text) and unicodedata.combining(text[end]):
        end -= 1
    words = list(_WORD.finditer(text, start, end))
    if len(words) < 2:
        return end
    cut = end if text[end - 1].isspace() or text[end].isspace() else words[-1].start()
    # Move a nearby negation and its object together. This is a boundary
    # heuristic only: do not expand abbreviations or change the user's text.
    for word in words[-5:]:
        cue = normalize(word.group()).strip(",:;")
        if (
            cue in {"không", "khong", "ko", "chưa", "chẳng", "đừng"}
            and word.start() > words[0].start()
        ):
            return word.start()
    return cut


def query_spans(text: str, limit: int) -> list[tuple[int, int]]:
    """Use the encoder's actual tokenizer, including its special tokens."""
    if encoder.token_lengths([text])[0] <= limit:
        return [(0, len(text))]

    ends = [m.end() for m in _SENTENCE_END.finditer(text)]
    if not ends or ends[-1] != len(text):
        ends.append(len(text))
    spans = []
    start = 0
    while start < len(text):
        end = _prefix_end(text, start, limit)
        boundaries = [i for i in ends if start < i <= end and text[start:i].strip()]
        if boundaries:
            end = boundaries[-1]
            # Keep direct questions at either end separate from filler.
            if start == 0 and text[: boundaries[0]].rstrip().endswith("?"):
                end = boundaries[0]
            elif (
                len(boundaries) > 1 and end == len(text) and text.rstrip().endswith("?")
            ):
                end = boundaries[-2]
        else:
            end = _word_break(text, start, end)
        if end <= start or not text[start:end].strip():
            raise QueryTooLong
        spans.append((start, end))
        start = end

    # A shorter prefix may tokenize differently after backing up to a word.
    if any(n > limit for n in encoder.token_lengths([text[a:b] for a, b in spans])):
        raise QueryTooLong
    return spans
