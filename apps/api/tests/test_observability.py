"""AI/RAG trace tests (ADR-033): a slice query emits a complete end-to-end trace, and the
trace carries NO passage text — anchors and hashes only (Chain E / I7 discipline).

Runs deterministically on in-memory fakes (no Postgres, no Claude), so it is a CI gate.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from policy_api.observability.trace import Tracer
from policy_api.slice.pipeline import answer_query
from policy_schema.models import Anchor, Claim, Passage

SENTINEL = "SENTINEL_CONTROLLED_PASSAGE_TEXT"

# --- a tiny in-memory corpus: one section parent, two paragraph children ------------

_PARENT = Passage(
    id="p-sec",
    manifestation_id="man01",
    parse_version=1,
    kind="section",
    text=f"{SENTINEL} section",
    anchor=Anchor("man01", 1, 1, 0, 20, "s1"),
)
_C1 = Passage(
    id="p-1",
    manifestation_id="man01",
    parse_version=1,
    kind="paragraph",
    text=f"{SENTINEL} the fiscal deficit rose to 5.2% of GDP in 2023",
    anchor=Anchor("man01", 1, 1, 21, 80, "s1"),
    parent_id="p-sec",
)
_C2 = Passage(
    id="p-2",
    manifestation_id="man01",
    parse_version=1,
    kind="paragraph",
    text=f"{SENTINEL} energy subsidies were reformed the following year",
    anchor=Anchor("man01", 1, 2, 0, 60, "s1"),
    parent_id="p-sec",
)
_BY_ID = {p.id: p for p in (_PARENT, _C1, _C2)}


class FakeStore:
    """Implements the MetadataStore + VectorStore surface answer_query needs."""

    def get_passage(self, passage_id: str) -> Passage | None:
        return _BY_ID.get(passage_id)

    def get_children(self, parent_id: str) -> list[Passage]:
        return [p for p in _BY_ID.values() if p.parent_id == parent_id]

    def search(self, vector: Sequence[float], k: int) -> list[tuple[str, float]]:
        return [("p-1", 0.9), ("p-2", 0.8)][:k]

    def save_passages(self, passages: Sequence[Passage]) -> None:  # pragma: no cover
        ...

    def upsert(self, items: Sequence[object]) -> None:  # pragma: no cover
        ...


class FakeEmbedding:
    name = "fake-embed"
    version = "0"
    dim = 3

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]


class CitingGenerator:
    """Emits one claim citing a real closure anchor — passes L1."""

    name = "claude-opus-4-8"
    version = "fake"

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        return [Claim(text=f"{SENTINEL} answer", citation_anchor_ids=[allowed_anchor_ids[0]])]


class FabricatingGenerator:
    """Cites an anchor outside the closure — L1 rejects, so the pipeline abstains."""

    name = "claude-opus-4-8"
    version = "fake"

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        return [Claim(text="fabricated", citation_anchor_ids=["man01:v1:p9:0-1"])]


def test_answered_query_emits_a_complete_trace() -> None:
    tracer = Tracer()
    answer, _ = answer_query(
        f"{SENTINEL} what was the deficit?",
        FakeStore(),  # type: ignore[arg-type]
        FakeEmbedding(),
        CitingGenerator(),
        tracer=tracer,
    )
    trace = tracer.build()

    assert not answer.abstained
    assert trace.retrieval_anchor_ids  # closure anchors recorded
    assert trace.reranked_anchor_ids  # child hits recorded
    assert len(trace.claims) == 1
    assert trace.claims[0].l1_passed is True
    # The claim cites an anchor from the supplied-context closure (that is what L1 checks).
    assert set(trace.claims[0].cited_anchor_ids) <= set(trace.retrieval_anchor_ids)
    assert trace.model_name == "claude-opus-4-8"
    assert trace.abstained is False


def test_trace_contains_no_passage_text() -> None:
    tracer = Tracer()
    answer_query(
        f"{SENTINEL} what was the deficit?",
        FakeStore(),  # type: ignore[arg-type]
        FakeEmbedding(),
        CitingGenerator(),
        tracer=tracer,
    )
    serialised = json.dumps(tracer.build().to_dict())
    # The controlling assertion: not one byte of passage/query/claim text reaches the trace.
    assert SENTINEL not in serialised
    # Anchor ids (identifiers, not content) are expected to be present.
    assert _C1.anchor.anchor_id in serialised


def test_abstention_is_a_recorded_state() -> None:
    tracer = Tracer()
    answer, _ = answer_query(
        "unanswerable",
        FakeStore(),  # type: ignore[arg-type]
        FakeEmbedding(),
        FabricatingGenerator(),
        tracer=tracer,
    )
    trace = tracer.build()
    assert answer.abstained is True
    assert trace.abstained is True
    # The fabricated (out-of-closure) claim is traced with l1_passed=False, not hidden.
    assert any(c.l1_passed is False for c in trace.claims)
    assert trace.model_name == "claude-opus-4-8"
