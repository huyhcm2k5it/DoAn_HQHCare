"""Read a fresh FAQ projection for the configured facility on each turn."""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.retrieval.decision import FAQSearch
from app.retrieval.faq import FAQVersion
from app.retrieval.hybrid import HybridIndex

PROJECTION = """
    SELECT e.faq_code, v.version_id, v.facility_code, v.question, v.answer,
           v.source_ref, v.status, v.approved_by, v.approved_at,
           v.valid_from, v.valid_to
    FROM faq_versions v JOIN faq_entries e ON e.faq_id = v.faq_id
    WHERE v.facility_code = :facility AND v.status = 'APPROVED'
    ORDER BY e.faq_code, v.version_no
"""


@dataclass(frozen=True)
class FAQSource:
    engine: Engine

    def snapshot(self, facility: str) -> tuple[FAQVersion, ...]:
        # Keep scheduled approvals. The index applies the same instant to every row.
        try:
            with self.engine.connect() as conn:
                rows = conn.execute(text(PROJECTION), {"facility": facility}).mappings()
                return tuple(FAQVersion.model_validate(row) for row in rows)
        except (SQLAlchemyError, ValueError):
            raise ConnectionError("FAQ source unavailable") from None

    async def __call__(self, facility: str, cid: str) -> tuple[FAQVersion, ...]:
        return await asyncio.to_thread(self.snapshot, facility)

    def ready(self, search: FAQSearch, facility: str, expected_version: str) -> bool:
        """Source/index part of the host's synchronous readiness callback."""
        index = search.index
        if not facility.strip() or index.faq_version != expected_version:
            return False
        # Hybrid already checked that both document sets are identical.
        if isinstance(index, HybridIndex):
            index = index.bm25
        try:
            current = self.snapshot(facility)
        except ConnectionError:
            return False
        return bool(
            index._eligible(facility=facility, at=datetime.now(UTC), current=current)
        )
