"""Structure-aware hierarchical chunking with immutable anchors (ADR-010) + tables (ADR-045).

Each page becomes a ``section`` parent; its paragraphs become ``paragraph`` children; each
parsed table becomes one or more atomic ``table`` Passages. Every Passage carries the ADR-012
controlling fields denormalised down from the owning Document, so the filtered lexical/vector
stores can never return a forbidden row.

**Table rules (ADR-045):** a table is never split mid-grid and never flattened into prose. A
table too large for one chunk is split **by row groups with the header rows repeated into each
group**; every cell keeps its *original* ``(row, col)`` so a cell anchor resolves to exactly
one source location regardless of which row-group Passage carries it.
"""

from __future__ import annotations

from policy_schema.models import Anchor, Document, Passage, Table, TableCell

from policy_ingest.parse import ParsedDocument, ParsedPage, ParsedTable

# A table with more than this many *body* rows splits into repeated-header row groups.
DEFAULT_MAX_BODY_ROWS = 20


def _control_fields(doc: Document) -> dict[str, object]:
    return {
        "tenant_scope": doc.tenant_scope,
        "visibility": doc.visibility,
        "may_generate_ai_derivative": doc.may_generate_ai_derivative,
    }


def _header_rows(table: Table) -> list[int]:
    return sorted({c.row for c in table.cells if c.is_header})


def _body_rows(table: Table) -> list[int]:
    return sorted({c.row for c in table.cells if not c.is_header})


def _cells_for_rows(table: Table, rows: set[int]) -> tuple[TableCell, ...]:
    """All cells whose original row is in ``rows`` — complete rows only, never a partial grid."""
    return tuple(c for c in table.cells if c.row in rows)


def chunk_table(
    parsed: ParsedTable,
    doc: Document,
    manifestation_id: str,
    parse_version: int,
    section_path: str,
    parent_id: str,
    seq: int,
    *,
    max_body_rows: int = DEFAULT_MAX_BODY_ROWS,
) -> list[Passage]:
    """One atomic table Passage, or several repeated-header row-group Passages (ADR-045)."""
    table = parsed.table
    header_rows = _header_rows(table)
    body_rows = _body_rows(table)
    control = _control_fields(doc)

    # Partition body rows into groups; a single group when the table fits.
    if len(body_rows) <= max_body_rows:
        groups = [body_rows]
    else:
        groups = [body_rows[i : i + max_body_rows] for i in range(0, len(body_rows), max_body_rows)]

    passages: list[Passage] = []
    for group_idx, group_body in enumerate(groups):
        rows_in_group = set(header_rows) | set(group_body)
        group_cells = _cells_for_rows(table, rows_in_group)
        group_table = Table(
            table_id=table.table_id,
            n_rows=table.n_rows,
            n_cols=table.n_cols,
            cells=group_cells,
        )
        text = _render_table_text(group_table, header_rows)
        passage_id = f"{manifestation_id}:v{parse_version}:tbl:{seq}:{group_idx}"
        passages.append(
            Passage(
                id=passage_id,
                manifestation_id=manifestation_id,
                parse_version=parse_version,
                kind="table",
                text=text,
                anchor=Anchor(
                    manifestation_id=manifestation_id,
                    parse_version=parse_version,
                    page=parsed.page,
                    char_start=parsed.char_start,
                    char_end=parsed.char_end,
                    section_path=section_path,
                    table_id=table.table_id,
                ),
                parent_id=parent_id,
                table=group_table,
                numeric_density=group_table.numeric_density,
                **control,  # type: ignore[arg-type]
            )
        )
    return passages


def _render_table_text(table: Table, header_rows: list[int]) -> str:
    """A stable pipe-delimited text rendering with header rows first (for lexical index)."""
    rows: dict[int, dict[int, str]] = {}
    for c in table.cells:
        rows.setdefault(c.row, {})[c.col] = c.text
    ordered = sorted(rows)
    lines: list[str] = []
    for r in ordered:
        cols = rows[r]
        line = " | ".join(cols.get(c, "") for c in range(table.n_cols))
        lines.append(line)
    return "\n".join(lines)


def chunk_document(
    parsed: ParsedDocument,
    doc: Document,
    *,
    max_body_rows: int = DEFAULT_MAX_BODY_ROWS,
) -> list[Passage]:
    """Build section parents, paragraph children, and atomic table Passages (ADR-010/045)."""
    manifestation_id = parsed.manifestation_id
    parse_version = parsed.parse_version
    control = _control_fields(doc)
    passages: list[Passage] = []

    for page in parsed.pages:
        if not page.text.strip():
            continue
        section_path = f"page-{page.page}"
        parent_id = f"{manifestation_id}:v{parse_version}:sec:{page.page}"
        passages.append(
            Passage(
                id=parent_id,
                manifestation_id=manifestation_id,
                parse_version=parse_version,
                kind="section",
                text=page.text,
                anchor=Anchor(
                    manifestation_id=manifestation_id,
                    parse_version=parse_version,
                    page=page.page,
                    char_start=0,
                    char_end=len(page.text),
                    section_path=section_path,
                ),
                parent_id=None,
                **control,  # type: ignore[arg-type]
            )
        )
        passages.extend(
            _chunk_page_children(
                page, doc, manifestation_id, parse_version, section_path, parent_id, max_body_rows
            )
        )
    return passages


def _chunk_page_children(
    page: ParsedPage,
    doc: Document,
    manifestation_id: str,
    parse_version: int,
    section_path: str,
    parent_id: str,
    max_body_rows: int,
) -> list[Passage]:
    control = _control_fields(doc)
    out: list[Passage] = []
    for block_idx, block in enumerate(page.blocks):
        out.append(
            Passage(
                id=f"{manifestation_id}:v{parse_version}:par:{page.page}:{block_idx}",
                manifestation_id=manifestation_id,
                parse_version=parse_version,
                kind="paragraph",
                text=block.text,
                anchor=Anchor(
                    manifestation_id=manifestation_id,
                    parse_version=parse_version,
                    page=page.page,
                    char_start=block.char_start,
                    char_end=block.char_end,
                    section_path=section_path,
                ),
                parent_id=parent_id,
                **control,  # type: ignore[arg-type]
            )
        )
    for tbl_idx, parsed_table in enumerate(page.tables):
        out.extend(
            chunk_table(
                parsed_table,
                doc,
                manifestation_id,
                parse_version,
                section_path,
                parent_id,
                tbl_idx,
                max_body_rows=max_body_rows,
            )
        )
    return out
