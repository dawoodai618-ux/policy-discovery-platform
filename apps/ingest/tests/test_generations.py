"""Gate: a re-parse makes a new generation and an old→new mapping (ADR-036)."""

from __future__ import annotations

from policy_ingest.anchors import map_generations
from policy_ingest.chunk import chunk_document
from policy_ingest.parse import ParsedDocument, _extract_page
from policy_schema.models import Document, Passage

_DOC = Document(id="doc-1", work_id="w1", title="Policy Brief", source_url="http://x")

_OLD_PAGE = (
    "Alpha paragraph about fiscal policy and the deficit.\n\nBeta paragraph about trade tariffs."
)
# Re-parse (a better parser): Alpha is reworded, Beta no longer resolves as a passage.
_NEW_PAGE = "Alpha paragraph about fiscal policy and the deficit with improved wording here."


def _passages(page_text: str, parse_version: int) -> list[Passage]:
    page = _extract_page(page_text, 1, "man-1")
    pdoc = ParsedDocument("man-1", parse_version, "fake", "1", "local", 1.0, (page,))
    return [p for p in chunk_document(pdoc, _DOC) if p.kind == "paragraph"]


def test_reparse_creates_a_new_generation_not_an_in_place_edit() -> None:
    old = _passages(_OLD_PAGE, parse_version=1)
    new = _passages(_NEW_PAGE, parse_version=2)
    # Old anchors carry v1; new anchors carry v2 — distinct generations coexist.
    assert all(":v1:" in p.anchor.anchor_id for p in old)
    assert all(":v2:" in p.anchor.anchor_id for p in new)
    assert {p.anchor.anchor_id for p in old}.isdisjoint({p.anchor.anchor_id for p in new})


def test_mapping_resolves_the_reworded_passage_and_marks_the_dropped_one_unresolvable() -> None:
    old = _passages(_OLD_PAGE, parse_version=1)
    new = _passages(_NEW_PAGE, parse_version=2)
    mappings = map_generations(old, new)

    assert len(mappings) == len(old)
    assert all(m.old_parse_version == 1 and m.new_parse_version == 2 for m in mappings)

    by_old = {m.old_anchor_id: m for m in mappings}
    alpha_old = next(p for p in old if p.text.startswith("Alpha")).anchor.anchor_id
    beta_old = next(p for p in old if p.text.startswith("Beta")).anchor.anchor_id

    # The reworded Alpha resolves to a v2 anchor…
    alpha_new = by_old[alpha_old].new_anchor_id
    assert alpha_new is not None
    assert ":v2:" in alpha_new
    # …and the dropped Beta is honestly recorded as unresolvable, not resolved to wrong text.
    assert by_old[beta_old].new_anchor_id is None
