"""The ADR-013 four-stage retriever, entitlement-filtered and closure-terminated.

    filtered hybrid (BM25 ∥ vector) → RRF fusion → cross-encoder rerank → parent expansion

Three invariants, all load-bearing:

* **Predicates apply BEFORE fusion (ADR-013/050).** The resolved ``PredicateProfile`` selects the
  permitted passage ids from the denormalised control fields, and *that set* is handed to both
  arms' ``search``. Neither arm ever ranks — then discards — forbidden content, so filtered recall
  cannot silently degrade and no unentitled passage can reach fusion, the reranker, the closure or
  a citation.
* **Rerank is per-path (ADR-013).** ``reranker=None`` is the facet-browse / latency path (fusion
  order kept); a real cross-encoder is passed on the AI-answer path.
* **Generation runs on the ADR-035 closure over ORIGINAL passages (ADR-051).** Selection ranks
  child chunks; the closure — selected children, their parents, and every descendant of those
  parents — is what L1 validates against, and every citable anchor resolves to source text, never
  to augmented/generated text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from policy_schema.interfaces import (
    EmbeddingModel,
    FilteredVectorStore,
    LexicalStore,
    MetadataStore,
    Reranker,
)
from policy_schema.models import Passage

from policy_api.access.entitlements import ControlFields, PredicateProfile
from policy_api.retrieval.fusion import rrf_fuse


@dataclass(frozen=True, slots=True)
class SuppliedContext:
    """The ADR-035 closure handed to generation + verification (original passages only)."""

    children: list[Passage]
    closure: list[Passage]
    allowed_anchor_ids: list[str]
    context_text: str

    @property
    def is_empty(self) -> bool:
        return not self.closure


def _closure_passages(
    children: Sequence[Passage], store: MetadataStore, profile: PredicateProfile
) -> list[Passage]:
    """children + parents + every descendant of those parents (ADR-035), predicate-filtered.

    Parent expansion widens the context, so it can pull in a *sibling* the retrieval predicate
    already excluded — e.g. a passage private to another tenant under the same section. The
    closure feeds the generation prompt, so an unentitled passage here is a rights leak at the
    generation boundary (Chain A / ADR-039). Every passage the expansion touches is therefore
    re-checked against ``profile.permits`` on its own denormalised control fields — the second
    independent enforcement of ADR-020's "two layers", applied where retrieval hands off to
    generation.
    """

    def permitted(p: Passage) -> bool:
        return profile.permits(ControlFields.of(p))

    by_id: dict[str, Passage] = {c.id: c for c in children if permitted(c)}
    for child in children:
        if child.parent_id is None:
            continue
        parent = store.get_passage(child.parent_id)
        if parent is None or not permitted(parent):
            continue
        by_id.setdefault(parent.id, parent)
        for descendant in store.get_children(parent.id):
            if permitted(descendant):
                by_id.setdefault(descendant.id, descendant)
    return list(by_id.values())


def _render_context(closure: Sequence[Passage]) -> str:
    lines = [f"[{p.anchor.anchor_id}] {p.text}" for p in closure if p.kind == "paragraph"]
    return "\n\n".join(lines)


def permitted_ids(
    profile: PredicateProfile, control_fields_by_id: Mapping[str, ControlFields]
) -> frozenset[str]:
    """The ADR-012 mandatory-predicate set: ids this profile permits, from denormalised fields.

    In production these fields are columns on every vector/lexical row and this becomes index
    selection (a WHERE clause + a partial/partitioned index, ADR-050); in-process it is this
    pure filter. Either way it runs *before* the arms search.
    """
    return frozenset(pid for pid, cf in control_fields_by_id.items() if profile.permits(cf))


def retrieve(
    query: str,
    *,
    embedder: EmbeddingModel,
    vectors: FilteredVectorStore,
    lexical: LexicalStore,
    metadata: MetadataStore,
    profile: PredicateProfile,
    control_fields_by_id: Mapping[str, ControlFields],
    reranker: Reranker | None = None,
    n_candidates: int = 50,
    top_k: int = 5,
) -> SuppliedContext:
    """Run the four stages under ``profile`` and return the closure for generation."""
    allowed = permitted_ids(profile, control_fields_by_id)

    query_vec = embedder.embed_query(query)
    vec_hits = vectors.search(query_vec, n_candidates, allowed)
    lex_hits = lexical.search(query, n_candidates, allowed)

    fused = rrf_fuse([[pid for pid, _ in vec_hits], [pid for pid, _ in lex_hits]])
    fused_ids = [pid for pid, _ in fused][:n_candidates]

    # Build (id, ORIGINAL text) candidates for the reranker — a selection signal only (ADR-051).
    candidates: list[tuple[str, str]] = []
    for pid in fused_ids:
        passage = metadata.get_passage(pid)
        if passage is not None:
            candidates.append((pid, passage.text))

    if reranker is not None:
        ordered = [pid for pid, _score in reranker.rerank(query, candidates)]
    else:
        ordered = [pid for pid, _text in candidates]

    children: list[Passage] = []
    for pid in ordered[:top_k]:
        passage = metadata.get_passage(pid)
        if passage is not None:
            children.append(passage)

    closure = _closure_passages(children, metadata, profile)
    allowed_anchor_ids = sorted({p.anchor.anchor_id for p in closure})
    return SuppliedContext(
        children=children,
        closure=closure,
        allowed_anchor_ids=allowed_anchor_ids,
        context_text=_render_context(closure),
    )


def ranked_anchor_ids(context: SuppliedContext) -> list[str]:
    """The reranked child anchors, best-first — the Tier-1 eval run for this query (ADR-019)."""
    return [c.anchor.anchor_id for c in context.children]


__all__ = [
    "SuppliedContext",
    "permitted_ids",
    "ranked_anchor_ids",
    "retrieve",
]
