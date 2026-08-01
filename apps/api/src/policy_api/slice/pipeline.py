"""The M1 spine wired end to end: ingest one PDF; answer one query, cited or abstaining."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from policy_schema.interfaces import EmbeddingModel, Generator
from policy_schema.models import Answer

from policy_api.observability.trace import Tracer
from policy_api.slice import ingest as ingest_mod
from policy_api.slice.retrieve import SuppliedContext, retrieve
from policy_api.slice.stores import PostgresStore
from policy_api.slice.verify import l1_valid, verify

# ADR-015: on a failed grounding gate, regenerate once, then abstain.
_MAX_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class IngestResult:
    manifestation_id: str
    n_passages: int
    n_embedded: int


def ingest_pdf(pdf_path: Path, store: PostgresStore, embedder: EmbeddingModel) -> IngestResult:
    content_hash = ingest_mod.content_hash(pdf_path)
    manifestation_id = f"man-{content_hash[:12]}"

    pages = ingest_mod.extract_pages(pdf_path)
    passages = ingest_mod.chunk_pages(pages, manifestation_id)

    store.ensure_schema()
    store.save_document(
        doc_id=f"doc-{content_hash[:12]}",
        title=pdf_path.stem,
        source_url=str(pdf_path),
    )
    store.save_passages(passages)

    children = [p for p in passages if p.kind == "paragraph"]
    vectors = embedder.embed([c.text for c in children])
    store.upsert(
        [
            (
                child.id,
                vector,
                {"model": embedder.name, "model_version": embedder.version, "dim": embedder.dim},
            )
            for child, vector in zip(children, vectors, strict=True)
        ]
    )
    return IngestResult(
        manifestation_id=manifestation_id,
        n_passages=len(passages),
        n_embedded=len(children),
    )


def answer_query(
    query: str,
    store: PostgresStore,
    embedder: EmbeddingModel,
    generator: Generator,
    k: int = 5,
    tracer: Tracer | None = None,
) -> tuple[Answer, SuppliedContext]:
    context = retrieve(query, store, store, embedder, k)
    if tracer is not None:
        tracer.record_query(query)
        # Retrieval span = the closure anchors; rerank is a pass-through in M1 (M5), so the
        # reranked span is the child hits it operated on.
        tracer.record_retrieval(context.allowed_anchor_ids)
        tracer.record_rerank(sorted({c.anchor.anchor_id for c in context.children}))
    if context.is_empty:
        if tracer is not None:
            tracer.record_generation(generator.name, generator.version)
            tracer.record_abstain()
        return Answer.abstain(), context

    answer = Answer.abstain()
    for _ in range(_MAX_ATTEMPTS):
        claims = generator.generate(query, context.context_text, context.allowed_anchor_ids)
        if tracer is not None:
            for claim in claims:
                tracer.record_claim(
                    claim.text,
                    claim.citation_anchor_ids,
                    l1_valid(claim, context.allowed_anchor_ids),
                )
        answer = verify(claims, context.allowed_anchor_ids)
        if not answer.abstained:
            break
    if tracer is not None:
        tracer.record_generation(generator.name, generator.version)
        if answer.abstained:
            tracer.record_abstain()
    return answer, context
