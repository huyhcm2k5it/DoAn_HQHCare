import asyncio
from types import SimpleNamespace

import pytest

from app.retrieval import preview as module
from app.settings import Settings


def test_draft_faq_is_explicit_stateless_and_detects_bundle_changes(
    tmp_path, monkeypatch
):
    assert not Settings(_env_file=None).faq_preview
    (tmp_path / "drafts.json").write_text("[]")
    (tmp_path / "report.json").write_text("{}")
    monkeypatch.setattr(
        module,
        "preview",
        lambda report, raw: SimpleNamespace(
            docs={"A": ("Câu A", "Đáp A"), "B": ("Câu B", "Đáp B")},
            profile=SimpleNamespace(candidates=lambda hits: hits),
            run=SimpleNamespace(
                rank=lambda text, profile: [[SimpleNamespace(code=text)]]
            ),
        ),
    )
    faq = module.PreviewFAQ(tmp_path)

    async def calls():
        return await asyncio.gather(
            faq("A", None, None, "1"), faq("B", None, None, "2")
        )

    first, second = asyncio.run(calls())
    assert "chưa được duyệt" in first and "Đáp A" in first and "Đáp B" not in first
    assert "Đáp B" in second and "Đáp A" not in second
    assert faq.ready()
    (tmp_path / "drafts.json").write_text("[{}]")
    assert not faq.ready()


def test_draft_faq_rejects_mismatched_calibration(tmp_path):
    (tmp_path / "drafts.json").write_text("[]")
    (tmp_path / "report.json").write_text('{"corpus":"approved"}')
    with pytest.raises(ValueError):
        module.PreviewFAQ(tmp_path)
