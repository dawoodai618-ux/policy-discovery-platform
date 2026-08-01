"""Gate: tables are atomic; row-group splits repeat headers; cell anchors resolve (ADR-045)."""

from __future__ import annotations

from policy_ingest.chunk import chunk_document, chunk_table
from policy_ingest.parse import ParsedTable, _extract_page
from policy_schema.models import Anchor, Document, Table, TableCell

_DOC = Document(id="doc-1", work_id="w1", title="Budget Report", source_url="http://x")


def _grid() -> Table:
    header = ["Country", "Year", "Deficit %"]
    body = [
        ["Pakistan", "2021", "6.1"],
        ["Pakistan", "2022", "7.9"],
        ["Pakistan", "2023", "5.2"],
        ["India", "2022", "6.4"],
        ["India", "2023", "5.9"],
    ]
    cells: list[TableCell] = []
    for c, text in enumerate(header):
        cells.append(TableCell(row=0, col=c, text=text, is_header=True))
    for r, row in enumerate(body, start=1):
        for c, text in enumerate(row):
            cells.append(TableCell(row=r, col=c, text=text))
    return Table(table_id="T1", n_rows=6, n_cols=3, cells=tuple(cells))


def test_small_table_is_one_atomic_passage() -> None:
    parsed = ParsedTable(page=1, char_start=0, char_end=10, table=_grid())
    passages = chunk_table(
        parsed, _DOC, "man-1", 1, "page-1", "man-1:v1:sec:1", 0, max_body_rows=20
    )
    assert len(passages) == 1
    assert passages[0].kind == "table"
    assert passages[0].table is not None
    assert passages[0].table.n_rows == 6  # original grid dimensions preserved


def test_large_table_splits_by_row_groups_never_mid_grid() -> None:
    parsed = ParsedTable(page=1, char_start=0, char_end=10, table=_grid())
    # 5 body rows, max 2 per group -> 3 row-group passages.
    passages = chunk_table(parsed, _DOC, "man-1", 1, "page-1", "man-1:v1:sec:1", 0, max_body_rows=2)
    assert len(passages) == 3

    for p in passages:
        assert p.table is not None
        grid = p.table
        # Headers repeated into every group.
        header_cols = {c.col for c in grid.cells if c.is_header and c.row == 0}
        assert header_cols == {0, 1, 2}
        # No mid-grid split: every body row present carries ALL columns.
        body_rows = {c.row for c in grid.cells if not c.is_header}
        for r in body_rows:
            cols = {c.col for c in grid.cells if c.row == r}
            assert cols == {0, 1, 2}


def test_cell_anchor_resolves_in_the_group_that_carries_it() -> None:
    parsed = ParsedTable(page=1, char_start=0, char_end=10, table=_grid())
    passages = chunk_table(parsed, _DOC, "man-1", 1, "page-1", "man-1:v1:sec:1", 0, max_body_rows=2)

    # Original row 3 ("Pakistan", "2023", "5.2") falls in the 2nd row group.
    row, col = 3, 2
    target = Anchor("man-1", 1, 1, 0, 10, "page-1", table_id="T1", row=row, col=col)
    carriers = [p for p in passages if p.table and p.table.cell(row, col) is not None]
    assert len(carriers) == 1
    assert carriers[0].table is not None
    assert carriers[0].table.cell(row, col) == "5.2"
    # The cell anchor id is stable and carries the table coordinates.
    assert target.anchor_id.endswith(":tT1:r3:c2")


def test_numeric_density_flags_a_figure_dense_table() -> None:
    parsed = ParsedTable(page=1, char_start=0, char_end=10, table=_grid())
    passages = chunk_table(
        parsed, _DOC, "man-1", 1, "page-1", "man-1:v1:sec:1", 0, max_body_rows=20
    )
    # One of three columns (Year, Deficit) is numeric -> ~2/3 of body cells numeric.
    assert passages[0].numeric_density > 0.5


def test_parser_detects_a_pipe_delimited_table_and_chunker_keeps_it_atomic() -> None:
    page_text = (
        "Budget summary\n\n"
        "Country | Year | Deficit\n| Pakistan | 2023 | 5.2 |\n| India | 2023 | 5.9 |"
    )
    parsed_page = _extract_page(page_text, 1, "man-1")
    assert len(parsed_page.tables) == 1

    from policy_ingest.parse import ParsedDocument

    pdoc = ParsedDocument("man-1", 1, "fake", "1", "local", 1.0, (parsed_page,))
    passages = chunk_document(pdoc, _DOC)
    table_passages = [p for p in passages if p.kind == "table"]
    assert len(table_passages) == 1
    assert table_passages[0].table is not None
    assert table_passages[0].table.cell(1, 0) == "Pakistan"
