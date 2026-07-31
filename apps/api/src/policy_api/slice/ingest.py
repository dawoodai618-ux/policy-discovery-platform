"""Ingest one PDF: extract text -> paragraph chunk with immutable anchors (ADR-010/036).

M1 chunking is deliberately naive (page = section parent, paragraph = child) — the
production structure-aware chunker, tables and contextual augmentation are M4. What is
*not* naive, because grounding depends on it, is the anchor: every child paragraph carries
a real ``(manifestation_id, parse_version, page, char_span, section_path)`` that resolves
back to an exact span in the source.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from policy_schema.models import Anchor, Passage

# Split on one-or-more blank lines; a page with no blank lines stays one paragraph.
_PARA_SPLIT = re.compile(r"\n\s*\n+")


def content_hash(pdf_path: Path) -> str:
    return hashlib.sha256(pdf_path.read_bytes()).hexdigest()


def extract_pages(pdf_path: Path) -> list[str]:
    """Basic text extraction, no OCR (OCR/VLM are M4)."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    return [(page.extract_text() or "").strip() for page in reader.pages]


def _iter_paragraphs(page_text: str) -> list[tuple[int, int, str]]:
    """Yield (char_start, char_end, text) for each paragraph, offsets into page_text."""
    out: list[tuple[int, int, str]] = []
    cursor = 0
    for chunk in _PARA_SPLIT.split(page_text):
        text = chunk.strip()
        if not text:
            continue
        start = page_text.find(chunk, cursor)
        if start < 0:  # defensive; whitespace normalisation shouldn't lose the chunk
            start = cursor
        end = start + len(chunk)
        cursor = end
        out.append((start, end, text))
    return out


def chunk_pages(pages: list[str], manifestation_id: str, parse_version: int = 1) -> list[Passage]:
    """Build section (page) parents and paragraph children with anchors.

    Returns parents and children in one list; children carry ``parent_id``.
    """
    passages: list[Passage] = []
    for page_index, page_text in enumerate(pages):
        page_number = page_index + 1
        if not page_text.strip():
            continue
        section_path = f"page-{page_number}"
        parent_id = f"{manifestation_id}:v{parse_version}:sec:{page_number}"
        parent = Passage(
            id=parent_id,
            manifestation_id=manifestation_id,
            parse_version=parse_version,
            kind="section",
            text=page_text,
            anchor=Anchor(
                manifestation_id=manifestation_id,
                parse_version=parse_version,
                page=page_number,
                char_start=0,
                char_end=len(page_text),
                section_path=section_path,
            ),
            parent_id=None,
        )
        passages.append(parent)
        for para_index, (start, end, text) in enumerate(_iter_paragraphs(page_text)):
            passages.append(
                Passage(
                    id=f"{manifestation_id}:v{parse_version}:par:{page_number}:{para_index}",
                    manifestation_id=manifestation_id,
                    parse_version=parse_version,
                    kind="paragraph",
                    text=text,
                    anchor=Anchor(
                        manifestation_id=manifestation_id,
                        parse_version=parse_version,
                        page=page_number,
                        char_start=start,
                        char_end=end,
                        section_path=section_path,
                    ),
                    parent_id=parent_id,
                )
            )
    return passages
