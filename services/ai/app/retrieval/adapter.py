"""Compatibility with the current async dialogue FAQ callback."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.response.templates import faq_answer
from app.retrieval.decision import FAQSearch
from app.retrieval.faq import BM25Index, FAQContext, FAQResult, FAQVersion
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import MiniLMIndex
from app.schemas import Intent, Slots

LoadCurrent = Callable[[str, str], Awaitable[Iterable[FAQVersion] | None]]


@dataclass(frozen=True)
class FAQAdapter:
    search: FAQSearch
    facility: str
    load_current: LoadCurrent
    fallback: FAQSearch | None = None
    bm25_verified: bool = False
    encoder_independent: bool = False

    def __post_init__(self):
        if self.fallback is None:
            return
        lexical = self.fallback.index
        primary = self.search.index
        semantic = primary.minilm if isinstance(primary, HybridIndex) else primary
        if not isinstance(lexical, BM25Index) or not isinstance(semantic, MiniLMIndex):
            raise TypeError("Expected semantic search and a BM25 fallback")
        # Reuse the release, version and content checks from Hybrid.
        HybridIndex(lexical, semantic)

    async def lookup(
        self, text: str, cid: str, *, pending: FAQContext | None = None
    ) -> FAQResult:
        current = await self.load_current(self.facility, cid)
        if current is None:
            return FAQResult("DATA_UNAVAILABLE")
        args = {
            "facility": self.facility,
            "at": datetime.now(UTC),
            "current": tuple(current),
            "pending": pending,
        }
        result = await asyncio.to_thread(self.search.ask, text, **args)
        if (
            result.status == "ENCODER_UNAVAILABLE"
            and self.fallback is not None
            and self.bm25_verified
            and self.encoder_independent
        ):
            logging.getLogger(__name__).warning(
                "FAQ method=bm25 reason=ENCODER_UNAVAILABLE primary=%s",
                self.search.thresholds.method,
            )
            return await asyncio.to_thread(self.fallback.ask, text, **args)
        return result

    async def __call__(
        self, text: str, intent: Intent, slots: Slots, cid: str
    ) -> str | None:
        # cid is a correlation ID, not a conversation key. The FSM owns slots.
        result = await self.lookup(text, cid)
        return self.render(result)

    @staticmethod
    def render(result: FAQResult) -> str | None:
        if result.answer is not None:
            return faq_answer(result.answer)
        if result.status == "CLARIFY":
            return result.question
        if result.status == "NO_MATCH":
            return None
        if result.status == "QUERY_TOO_LONG":
            return "Bạn có thể tách nội dung thành từng câu hỏi ngắn hơn không?"
        # The existing dialogue FSM handles ConnectionError as unavailable.
        raise ConnectionError(result.status)
