"""The durable, staged, rights-first ingestion pipeline (ADR-009/054) wired end to end.

``acquire → validate/rights-tag → sandboxed tiered parse → dedup → chunk → augment →
embed/persist``. Every stage is memoised through the content-hash-keyed artifact store, so an
unchanged input is never reprocessed and a change re-runs only the downstream stages whose
input hash changed — ``re-chunk without re-parse``, ``re-embed without re-chunk``. This is the
Temporal-workflow-shaped substrate; the ``# activity`` markers name where real Temporal
activity boundaries attach (ADR-054). No Temporal server is required for the invariant.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from policy_schema.interfaces import EmbeddingModel
from policy_schema.models import Document, Passage, PersistedVector

from policy_ingest.acquire import AcquiredDocument
from policy_ingest.artifacts import ArtifactStore, StageRun, staged
from policy_ingest.augment import (
    AugmentedChunk,
    ContextGenerator,
    TemplateContextGenerator,
    augment_children,
)
from policy_ingest.chunk import chunk_document
from policy_ingest.dedup import cluster_works
from policy_ingest.embed import DeterministicEmbedder, embed_and_persist
from policy_ingest.parse import LocalParser, ParsedDocument, Parser, tiered_parse
from policy_ingest.review_queue import ReviewQueue
from policy_ingest.security import SandboxedParseRunner
from policy_ingest.validate import ValidatedDocument, validate_and_tag

# Bump when the chunker's output shape changes — it participates in the artifact key so a
# chunker change re-runs chunk→augment→embed without re-parsing (ADR-009/054).
CHUNKER_VERSION = "1"


@dataclass(frozen=True, slots=True)
class Components:
    """The pluggable stack; local defaults keep CI provider-free (ADR-054)."""

    runner: SandboxedParseRunner
    local_parser: Parser
    ctxgen: ContextGenerator
    embedder: EmbeddingModel
    cloud_parser: Parser | None = None
    vlm_parser: Parser | None = None
    index_version: int = 1

    @staticmethod
    def local_defaults() -> Components:
        return Components(
            runner=SandboxedParseRunner(),
            local_parser=LocalParser(),
            ctxgen=TemplateContextGenerator(),
            embedder=DeterministicEmbedder(),
        )


@dataclass(frozen=True, slots=True)
class DocumentIngest:
    document: Document
    parse_tier: str
    passages: list[Passage]
    augmented: list[AugmentedChunk]
    vectors: list[PersistedVector]
    to_review: bool


@dataclass(frozen=True, slots=True)
class BatchResult:
    works: dict[str, list[str]]  # work_id -> document ids
    documents: dict[str, DocumentIngest]  # document id -> ingest
    run: StageRun
    review: ReviewQueue


def _parse_text(parsed: ParsedDocument) -> str:
    return "\n".join(p.text for p in parsed.pages)


def ingest_batch(
    acquired: list[AcquiredDocument],
    store: ArtifactStore,
    components: Components | None = None,
    *,
    parse_version: int = 1,
    run: StageRun | None = None,
    review: ReviewQueue | None = None,
) -> BatchResult:
    """Ingest a batch idempotently, clustering near-duplicates into Works (ADR-009)."""
    comp = components or Components.local_defaults()
    run = run if run is not None else StageRun()
    review = review if review is not None else ReviewQueue()

    # --- validate/rights-tag (before any parse artifact) + sandboxed tiered parse ---
    validated: dict[str, ValidatedDocument] = {}
    parsed: dict[str, ParsedDocument] = {}
    for acq in acquired:
        # activity: validate_and_tag — rights attached before exposure (ADR-009/012)
        vdoc = validate_and_tag(acq, work_id=f"work-prov-{acq.content_hash[:12]}")
        parse_key = (
            f"parse:{vdoc.content_hash}:{comp.local_parser.name}"
            f":{comp.local_parser.version}:pv{parse_version}"
        )
        # activity: tiered_parse inside the sandbox (ADR-026/041)
        pdoc = staged(
            store,
            run,
            parse_key,
            lambda v=vdoc: tiered_parse(
                v,
                comp.runner,
                comp.local_parser,
                cloud=comp.cloud_parser,
                vlm=comp.vlm_parser,
                parse_version=parse_version,
            ),
        )
        assert isinstance(pdoc, ParsedDocument)
        validated[vdoc.document.id] = vdoc
        parsed[vdoc.document.id] = pdoc

    # --- normalize → dedup into Works (ADR-009); ambiguous clusters → review ---
    # activity: cluster_works
    dedup = cluster_works([(doc_id, _parse_text(p)) for doc_id, p in parsed.items()])
    work_of: dict[str, str] = {}
    for work_id, members in dedup.works.items():
        for doc_id in members:
            work_of[doc_id] = work_id
    for a, b in dedup.review:
        review.add("ambiguous_dedup", f"{a}|{b}", "jaccard in review band")

    # --- per-document chunk → augment → embed/persist ---
    documents: dict[str, DocumentIngest] = {}
    for doc_id, vdoc in validated.items():
        pdoc = parsed[doc_id]
        document = replace(vdoc.document, work_id=work_of.get(doc_id, vdoc.document.work_id))
        to_review = pdoc.tier == "review_queue"
        if to_review:
            review.add("parse_failed_all_tiers", vdoc.manifestation_id, f"tier={pdoc.tier}")

        chunk_hash = store.content_hash(_parse_key(vdoc, comp, parse_version))
        chunk_key = f"chunk:{chunk_hash}:{CHUNKER_VERSION}"
        # activity: chunk_document (ADR-010/045)
        passages = staged(store, run, chunk_key, lambda p=pdoc, d=document: chunk_document(p, d))
        assert isinstance(passages, list)

        children = [p for p in passages if p.kind in ("paragraph", "table")]
        parents_by_id = {p.id: p for p in passages if p.kind == "section"}
        augment_hash = store.content_hash(chunk_key)
        augment_key = f"augment:{augment_hash}:{comp.ctxgen.name}:{comp.ctxgen.version}"
        # activity: augment_children (ADR-051) — retrieval-only, never citable
        augmented = staged(
            store,
            run,
            augment_key,
            lambda c=children, pb=parents_by_id, t=document.title: augment_children(
                c, pb, t, comp.ctxgen
            ),
        )
        assert isinstance(augmented, list)

        embed_hash = store.content_hash(augment_key)
        embed_key = (
            f"embed:{embed_hash}:{comp.embedder.name}:{comp.embedder.version}"
            f":idx{comp.index_version}"
        )
        # activity: embed_and_persist (ADR-011/037) — durable vector artifacts
        vectors = staged(
            store,
            run,
            embed_key,
            lambda a=augmented: embed_and_persist(
                a, comp.embedder, index_version=comp.index_version
            ),
        )
        assert isinstance(vectors, list)

        documents[doc_id] = DocumentIngest(
            document=document,
            parse_tier=pdoc.tier,
            passages=passages,
            augmented=augmented,
            vectors=vectors,
            to_review=to_review,
        )

    return BatchResult(works=dedup.works, documents=documents, run=run, review=review)


def _parse_key(vdoc: ValidatedDocument, comp: Components, parse_version: int) -> str:
    return (
        f"parse:{vdoc.content_hash}:{comp.local_parser.name}"
        f":{comp.local_parser.version}:pv{parse_version}"
    )
