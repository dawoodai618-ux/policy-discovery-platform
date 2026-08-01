"""Tiered, coordinate-preserving parse (ADR-009/041) into a structured ParsedDocument.

The default tier is a **local** parser on the worker plane; a page escalates to a
**cloud** document-AI tier only on a low-confidence structural signal, and to a **VLM**
tier only for the residual the cloud tier also fails — both governed by a page-percentage
budget. **Private / residency-bound content never escalates** (ADR-041): it fails to the
review queue instead. Cloud and VLM are injected seams (a callable Parser); the local
parser is a real, text-first structure parser over the M1 pypdf path.

Only ``LocalParser`` is implemented here; ``tiered_parse`` is the escalation policy that
the ADR-041 tiers plug into.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from policy_schema.models import Table, TableCell

ParseTier = Literal["local", "cloud", "vlm", "review_queue"]
BlockKind = Literal["heading", "paragraph"]

_PARA_SPLIT = re.compile(r"\n\s*\n+")
# A pipe-delimited row like ``| a | b |`` or ``a | b | c`` is treated as a table row.
_TABLE_ROW = re.compile(r"^\s*\|?.*\|.*\|?\s*$")


@dataclass(frozen=True, slots=True)
class ParsedBlock:
    kind: BlockKind
    page: int
    char_start: int
    char_end: int
    text: str


@dataclass(frozen=True, slots=True)
class ParsedTable:
    page: int
    char_start: int
    char_end: int
    table: Table


@dataclass(frozen=True, slots=True)
class ParsedPage:
    page: int
    text: str
    blocks: tuple[ParsedBlock, ...]
    tables: tuple[ParsedTable, ...]


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    manifestation_id: str
    parse_version: int
    parser_name: str
    parser_version: str
    tier: ParseTier
    confidence: float
    pages: tuple[ParsedPage, ...]


@runtime_checkable
class Parser(Protocol):
    """A parse tier; stamps its identity so ParsedDocument records which tier produced it."""

    name: str
    version: str

    def parse(
        self, data: bytes, *, manifestation_id: str, parse_version: int
    ) -> ParsedDocument: ...


def _split_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _parse_table_block(lines: list[str], page: int, table_id: str) -> Table:
    """Build a Table from contiguous pipe-delimited lines; row 0 is the header row."""
    rows = [_split_cells(ln) for ln in lines]
    n_cols = max((len(r) for r in rows), default=0)
    cells: list[TableCell] = []
    for r_idx, row in enumerate(rows):
        for c_idx in range(n_cols):
            text = row[c_idx] if c_idx < len(row) else ""
            cells.append(TableCell(row=r_idx, col=c_idx, text=text, is_header=(r_idx == 0)))
    return Table(table_id=table_id, n_rows=len(rows), n_cols=n_cols, cells=tuple(cells))


def _extract_page(page_text: str, page: int, manifestation_id: str) -> ParsedPage:
    blocks: list[ParsedBlock] = []
    tables: list[ParsedTable] = []
    cursor = 0
    table_seq = 0
    for chunk in _PARA_SPLIT.split(page_text):
        text = chunk.strip()
        if not text:
            continue
        start = page_text.find(chunk, cursor)
        if start < 0:
            start = cursor
        end = start + len(chunk)
        cursor = end
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if len(lines) >= 2 and all(_TABLE_ROW.match(ln) and "|" in ln for ln in lines):
            table_id = f"{manifestation_id}-p{page}-t{table_seq}"
            table_seq += 1
            tables.append(
                ParsedTable(
                    page=page,
                    char_start=start,
                    char_end=end,
                    table=_parse_table_block(lines, page, table_id),
                )
            )
        else:
            kind: BlockKind = "heading" if len(text) < 80 and "\n" not in text else "paragraph"
            blocks.append(
                ParsedBlock(kind=kind, page=page, char_start=start, char_end=end, text=text)
            )
    return ParsedPage(page=page, text=page_text, blocks=tuple(blocks), tables=tuple(tables))


def _confidence(pages: tuple[ParsedPage, ...]) -> float:
    """Structural confidence: share of pages that yielded any text (ADR-041 signal).

    A page with no extractable text (a scan with no text layer) is the low-confidence
    signal that drives escalation.
    """
    if not pages:
        return 0.0
    with_text = sum(1 for p in pages if p.text.strip())
    return with_text / len(pages)


class LocalParser:
    """Default local tier: text-first structure parse over pypdf (ADR-041 local default).

    Emits headings, paragraphs and pipe-delimited tables with char spans. Real layout/table
    fidelity is the Docling/cloud tier's job (ADR-054); this tier's confidence signal is what
    decides whether to escalate.
    """

    name = "local-pypdf"
    version = "1"

    def _pages_from_bytes(self, data: bytes) -> list[str]:
        from io import BytesIO

        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        return [(page.extract_text() or "").strip() for page in reader.pages]

    def parse(self, data: bytes, *, manifestation_id: str, parse_version: int) -> ParsedDocument:
        raw_pages = self._pages_from_bytes(data)
        pages = tuple(
            _extract_page(text, i + 1, manifestation_id) for i, text in enumerate(raw_pages)
        )
        return ParsedDocument(
            manifestation_id=manifestation_id,
            parse_version=parse_version,
            parser_name=self.name,
            parser_version=self.version,
            tier="local",
            confidence=_confidence(pages),
            pages=pages,
        )


def tiered_parse(
    validated: object,
    runner: object,
    local: Parser,
    *,
    cloud: Parser | None = None,
    vlm: Parser | None = None,
    parse_version: int = 1,
    confidence_threshold: float = 0.6,
) -> ParsedDocument:
    """Local-first parse with confidence-triggered escalation (ADR-041).

    Escalation to cloud/VLM happens only when local confidence is below threshold **and**
    the content is not private/residency-bound. Private content that parses poorly is routed
    to the review queue (``tier="review_queue"``), never off the local tier.
    """
    from policy_ingest.validate import ValidatedDocument

    assert isinstance(validated, ValidatedDocument)
    from policy_ingest.security import SandboxedParseRunner

    assert isinstance(runner, SandboxedParseRunner)

    result = runner.run(validated, local, parse_version=parse_version)
    assert isinstance(result, ParsedDocument)
    if result.confidence >= confidence_threshold:
        return result

    if validated.is_private:
        # Never escalate private/residency-bound content off the local tier (ADR-041).
        return _as_tier(result, "review_queue")

    escalation: tuple[tuple[ParseTier, Parser | None], ...] = (("cloud", cloud), ("vlm", vlm))
    for tier_name, tier_parser in escalation:
        if tier_parser is None:
            continue
        escalated = runner.run(validated, tier_parser, parse_version=parse_version)
        assert isinstance(escalated, ParsedDocument)
        if escalated.confidence >= confidence_threshold:
            return _as_tier(escalated, tier_name)
        result = _as_tier(escalated, tier_name)

    # All available tiers failed the confidence bar → review queue rather than a bad parse.
    return _as_tier(result, "review_queue")


def _as_tier(doc: ParsedDocument, tier: ParseTier) -> ParsedDocument:
    return ParsedDocument(
        manifestation_id=doc.manifestation_id,
        parse_version=doc.parse_version,
        parser_name=doc.parser_name,
        parser_version=doc.parser_version,
        tier=tier,
        confidence=doc.confidence,
        pages=doc.pages,
    )
