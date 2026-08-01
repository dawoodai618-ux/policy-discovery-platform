"""Gate: augmentation is retrieval-only; no anchor resolves into generated text (ADR-051)."""

from __future__ import annotations

from policy_ingest.augment import TemplateContextGenerator, augment_children
from policy_ingest.chunk import chunk_document
from policy_ingest.embed import DeterministicEmbedder, embed_and_persist
from policy_ingest.parse import ParsedDocument, _extract_page
from policy_schema.models import Document, Passage

_DOC = Document(id="doc-1", work_id="w1", title="Fiscal Outlook", source_url="http://x")
_PAGE = "The deficit rose to 5.2% in the following year.\n\nRevenue growth stayed below target."


def _passages() -> list[Passage]:
    page = _extract_page(_PAGE, 1, "man-1")
    pdoc = ParsedDocument("man-1", 1, "fake", "1", "local", 1.0, (page,))
    return chunk_document(pdoc, _DOC)


def test_augmented_text_differs_from_and_contains_the_original() -> None:
    passages = _passages()
    children = [p for p in passages if p.kind == "paragraph"]
    parents = {p.id: p for p in passages if p.kind == "section"}
    augmented = augment_children(children, parents, _DOC.title, TemplateContextGenerator())

    assert augmented, "expected augmented chunks"
    for a in augmented:
        # Augmented = generated context + original; the context genuinely adds situating text.
        assert a.context
        assert a.context in a.augmented_text
        assert a.original_text in a.augmented_text
        assert a.augmented_text != a.original_text


def test_no_anchor_resolves_into_generated_context() -> None:
    passages = _passages()
    children = [p for p in passages if p.kind == "paragraph"]
    parents = {p.id: p for p in passages if p.kind == "section"}
    augmented = augment_children(children, parents, _DOC.title, TemplateContextGenerator())

    # The citation substrate: every stored, citable passage's text.
    citable_by_anchor = {p.anchor.anchor_id: p.text for p in passages}
    citable_texts = set(citable_by_anchor.values())

    for a in augmented:
        # Resolving the anchor yields the ORIGINAL span, never the augmented text.
        assert citable_by_anchor[a.anchor_id] == a.original_text
        assert citable_by_anchor[a.anchor_id] != a.augmented_text
        # The generated context/augmented text is not itself any citable passage.
        assert a.augmented_text not in citable_texts
        assert a.context not in citable_texts


def test_vectors_embed_augmented_text_but_reference_the_citable_passage() -> None:
    passages = _passages()
    children = [p for p in passages if p.kind == "paragraph"]
    parents = {p.id: p for p in passages if p.kind == "section"}
    augmented = augment_children(children, parents, _DOC.title, TemplateContextGenerator())
    vectors = embed_and_persist(augmented, DeterministicEmbedder())

    by_id = {p.id: p for p in passages}
    for v in vectors:
        # The vector references a citable passage whose text is the ORIGINAL span…
        assert v.passage_id in by_id
        original = by_id[v.passage_id].text
        aug = next(a.augmented_text for a in augmented if a.passage_id == v.passage_id)
        # …while what was embedded (aug) differs from what a citation would show (original).
        assert aug != original
        # Durable-artifact key stamps the model/version/dim/index (ADR-037).
        assert v.key == (v.passage_id, "deterministic-hash", "1", 32, 1)
