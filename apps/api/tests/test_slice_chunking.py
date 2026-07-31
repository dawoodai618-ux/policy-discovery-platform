"""Chunking + immutable anchors (ADR-010/036) — deterministic, no DB/LLM.

The load-bearing guarantee here is that a passage anchor resolves back to the exact span in
the source, which is what makes a citation verifiable rather than asserted.
"""

from __future__ import annotations

from pathlib import Path

from policy_api.slice.ingest import chunk_pages, extract_pages
from policy_schema.models import Passage

SAMPLE_PDF = Path(__file__).parent / "data" / "sample_policy_brief.pdf"


def _paragraphs() -> tuple[list[str], list[Passage]]:
    pages = extract_pages(SAMPLE_PDF)
    passages = chunk_pages(pages, "man-test", parse_version=1)
    return pages, passages


def test_paragraph_anchor_resolves_to_its_exact_source_span() -> None:
    pages, passages = _paragraphs()
    paragraphs = [p for p in passages if p.kind == "paragraph"]
    assert paragraphs, "expected at least one paragraph passage"
    for passage in paragraphs:
        page_text = pages[passage.anchor.page - 1]
        span = page_text[passage.anchor.char_start : passage.anchor.char_end]
        assert span.strip() == passage.text


def test_anchor_id_carries_the_parse_version() -> None:
    _, passages = _paragraphs()
    anchor = passages[0].anchor
    assert f"v{anchor.parse_version}" in anchor.anchor_id


def test_every_child_links_to_a_section_parent() -> None:
    _, passages = _paragraphs()
    section_ids = {p.id for p in passages if p.kind == "section"}
    paragraphs = [p for p in passages if p.kind == "paragraph"]
    assert section_ids
    for passage in paragraphs:
        assert passage.parent_id in section_ids


def test_sample_contains_the_known_answerable_fact() -> None:
    # Guards the fixture: the emissions target must be present for the retrieval/generation tests.
    pages, _ = _paragraphs()
    assert any("45" in page for page in pages)
