"""Explicit opt-in to the unreviewed FAQ candidate for a local Web trial."""

import asyncio
import json
from pathlib import Path

from training.preview_faq import preview


class PreviewFAQ:
    def __init__(self, folder: Path):
        self.folder = folder
        self.raw = (folder / "drafts.json").read_bytes()
        self.report = (folder / "report.json").read_bytes()
        candidate = preview(json.loads(self.report), self.raw)
        self.docs = candidate.docs
        self.profile = candidate.profile
        self.run = candidate.run

    def ready(self):
        return (self.folder / "drafts.json").read_bytes() == self.raw and (
            self.folder / "report.json"
        ).read_bytes() == self.report

    def answer(self, text):
        # Ranking is shared, conversation choices are never kept on this object.
        groups = self.run.rank(text, self.profile)
        codes = list(
            dict.fromkeys(
                hit.code for hits in groups for hit in self.profile.candidates(hits)
            )
        )
        label = "[FAQ bản thử, chưa được duyệt] "
        if not codes:
            return label + "Chưa tìm được nội dung phù hợp. Bạn hỏi cụ thể hơn nhé."
        if len(codes) == 1:
            code = codes[0]
            return label + f"[{code}] {self.docs[code][1]}"
        return (
            label
            + "Bạn hãy nhập lại một trong các câu hỏi sau.\n"
            + "\n".join(self.docs[code][0] for code in codes[:3])
        )

    async def __call__(self, text, intent, slots, cid):
        return await asyncio.to_thread(self.answer, text)
