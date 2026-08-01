"""Deterministic corpus builders for retrieval tests (ADR-055 CI support).

Importable support code — not a pytest ``conftest`` — because ``--import-mode=importlib`` gives
test files no shared-module path, so builders that several test modules need must live in the
installed package. Everything here is deterministic and provider-free: the in-memory stores, the
bag-of-words embedder, and a small keyword-distinct corpus, assembled so BM25 and the vector arm
both rank the intended passage first and recall is a meaningful (not random) number in CI.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from policy_schema.models import SHARED, Anchor, Passage, PassageKind, TenantScope, Visibility

from policy_api.access.entitlements import (
    AI_PLAN,
    BASELINE_PLAN,
    ControlFields,
    Entitlement,
    EntitlementsService,
)
from policy_api.access.identity import Identity
from policy_api.retrieval.embedding import BagOfWordsEmbedder
from policy_api.retrieval.lexical import InMemoryBM25
from policy_api.retrieval.memory import InMemoryMetadataStore, InMemoryVectorStore


@dataclass(frozen=True, slots=True)
class Corpus:
    """A tiny indexed corpus + denormalised control fields, ready for the pipeline."""

    passages: tuple[Passage, ...]
    control_fields_by_id: dict[str, ControlFields]
    metadata: InMemoryMetadataStore
    vectors: InMemoryVectorStore
    lexical: InMemoryBM25
    embedder: BagOfWordsEmbedder

    def children(self) -> list[Passage]:
        return [p for p in self.passages if p.kind == "paragraph"]


def make_passage(
    pid: str,
    text: str,
    *,
    kind: PassageKind,
    parent_id: str | None,
    char_start: int,
    tenant_scope: TenantScope = SHARED,
    visibility: Visibility = "full_text",
    may_ai: bool = True,
) -> Passage:
    return Passage(
        id=pid,
        manifestation_id="man-test",
        parse_version=1,
        kind=kind,
        text=text,
        anchor=Anchor(
            manifestation_id="man-test",
            parse_version=1,
            page=1,
            char_start=char_start,
            char_end=char_start + len(text),
            section_path=parent_id or pid,
        ),
        parent_id=parent_id,
        tenant_scope=tenant_scope,
        visibility=visibility,
        may_generate_ai_derivative=may_ai,
    )


def index_corpus(passages: Sequence[Passage]) -> Corpus:
    """Index the paragraph children of ``passages`` into fresh in-memory stores."""
    metadata = InMemoryMetadataStore()
    metadata.save_passages(passages)
    embedder = BagOfWordsEmbedder()

    children = [p for p in passages if p.kind == "paragraph"]
    vectors = InMemoryVectorStore()
    vecs = embedder.embed([c.text for c in children])
    vectors.upsert(
        [(c.id, v, {"model": embedder.name}) for c, v in zip(children, vecs, strict=True)]
    )
    lexical = InMemoryBM25()
    lexical.index([(c.id, c.text) for c in children])

    return Corpus(
        passages=tuple(passages),
        control_fields_by_id={c.id: ControlFields.of(c) for c in children},
        metadata=metadata,
        vectors=vectors,
        lexical=lexical,
        embedder=embedder,
    )


def build_corpus(extra: Sequence[Passage] = ()) -> Corpus:
    """Two keyword-distinct sections of children, plus any ``extra`` passages."""
    passages: list[Passage] = [
        make_passage(
            "s1",
            "Fiscal policy and the budget deficit",
            kind="section",
            parent_id=None,
            char_start=0,
        ),
        make_passage(
            "s1c1",
            "The fiscal deficit rose to 5.2 percent of GDP in 2023.",
            kind="paragraph",
            parent_id="s1",
            char_start=40,
        ),
        make_passage(
            "s1c2",
            "Government revenue from taxation fell sharply that year.",
            kind="paragraph",
            parent_id="s1",
            char_start=100,
        ),
        make_passage(
            "s2",
            "Climate adaptation and renewable energy",
            kind="section",
            parent_id=None,
            char_start=200,
        ),
        make_passage(
            "s2c1",
            "Solar generation capacity expanded across rural districts.",
            kind="paragraph",
            parent_id="s2",
            char_start=240,
        ),
        make_passage(
            "s2c2",
            "Adaptation funding targeted flood-prone coastal regions.",
            kind="paragraph",
            parent_id="s2",
            char_start=300,
        ),
    ]
    passages.extend(extra)
    return index_corpus(passages)


def entitlement_for(
    *, tenant_id: str = "tenant-a", ai: bool = True, max_visibility: Visibility = "full_text"
) -> Entitlement:
    """Resolve a real Entitlement via the single authority (never hand-build a profile)."""
    plan = AI_PLAN if ai else BASELINE_PLAN
    if max_visibility != plan.max_visibility:
        plan = replace(plan, max_visibility=max_visibility)
    svc = EntitlementsService({tenant_id: plan}, BASELINE_PLAN)
    identity = Identity(user_id="u1", tenant_id=tenant_id, roles=frozenset({"researcher"}))
    return svc.resolve(identity)


__all__ = [
    "Corpus",
    "build_corpus",
    "entitlement_for",
    "index_corpus",
    "make_passage",
]
