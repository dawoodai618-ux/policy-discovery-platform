"""Streaming runs the same serve core as the batch path (ADR-039/047/048).

The streamed transport (:func:`stream_query`) previously re-verified hand-fed claims but never ran
the ADR-039 SoR re-check or the ADR-048 cache — so a rights revocation reached a *batch* answer but
not a *streamed* one. These tests pin that the shared core closes that gap: a revoked passage never
appears in the source set or any claim, and an identical request streams from the cache.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import ControlFields
from policy_api.generation.boundary import DictRightsSource
from policy_api.generation.cache import AnswerCache
from policy_api.generation.pipeline import stream_query
from policy_api.generation.stream import (
    AbstentionEvent,
    CompleteEvent,
    Event,
    SourceSetEvent,
    VerifiedClaimEvent,
)
from policy_api.generation.testing import EchoFirstPassageGenerator
from policy_api.retrieval.testing import Corpus, entitlement_for, index_corpus
from policy_schema.models import Anchor, Passage

# The revocation cases are cross-tenant/rights isolation (g1); the verify-then-emit ordering is the
# generation gate (g3). Both aspects are asserted here.
pytestmark = [pytest.mark.g1, pytest.mark.g3]

_QUERY = "fiscal deficit percent of GDP"


def _passage(
    pid: str, text: str, *, manifestation: str, kind: str, parent_id: str | None
) -> Passage:
    return Passage(
        id=pid,
        manifestation_id=manifestation,
        parse_version=1,
        kind=kind,  # type: ignore[arg-type]
        text=text,
        anchor=Anchor(manifestation, 1, 1, 0, len(text), parent_id or pid),
        parent_id=parent_id,
    )


def _two_manifestation_corpus() -> Corpus:
    """Two relevant children in two different manifestations, so one can be revoked in isolation."""
    passages = [
        _passage("sA", "Fiscal policy", manifestation="man-A", kind="section", parent_id=None),
        _passage(
            "sAc1",
            "The fiscal deficit rose to 5.2 percent of GDP in 2023.",
            manifestation="man-A",
            kind="paragraph",
            parent_id="sA",
        ),
        _passage("sB", "Fiscal outlook", manifestation="man-B", kind="section", parent_id=None),
        _passage(
            "sBc1",
            "The fiscal deficit widened to 6.1 percent of GDP in 2024.",
            manifestation="man-B",
            kind="paragraph",
            parent_id="sB",
        ),
    ]
    return index_corpus(passages)


def _stream(corpus: Corpus, **kwargs: object) -> list[Event]:
    return list(
        stream_query(
            _QUERY,
            entitlement=entitlement_for(),
            embedder=corpus.embedder,
            vectors=corpus.vectors,
            lexical=corpus.lexical,
            metadata=corpus.metadata,
            control_fields_by_id=corpus.control_fields_by_id,
            generator=EchoFirstPassageGenerator(),
            top_k=3,
            **kwargs,  # type: ignore[arg-type]
        )
    )


def test_stream_discloses_sources_then_a_verified_claim(corpus: Corpus) -> None:
    events = _stream(corpus)
    assert isinstance(events[0], SourceSetEvent)
    assert events[0].anchor_ids  # real sources disclosed first (ADR-047)
    claim_idx = next(i for i, e in enumerate(events) if isinstance(e, VerifiedClaimEvent))
    assert claim_idx > 0
    assert isinstance(events[-1], CompleteEvent)


def test_full_revocation_reaches_the_streamed_path(corpus: Corpus) -> None:
    # build_corpus shares one manifestation; revoking it empties the closure at the boundary.
    manifestation = corpus.passages[0].manifestation_id
    sor = DictRightsSource({manifestation: ControlFields()})
    assert any(isinstance(e, VerifiedClaimEvent) for e in _stream(corpus, sor=sor))

    sor.revoke(manifestation)
    events = _stream(corpus, sor=sor)
    assert events[0] == SourceSetEvent(anchor_ids=())  # no revoked source is ever disclosed
    assert not any(isinstance(e, VerifiedClaimEvent) for e in events)  # never streamed
    assert any(isinstance(e, AbstentionEvent) for e in events)
    assert isinstance(events[-1], CompleteEvent)


def test_partial_revocation_drops_only_the_revoked_manifestation() -> None:
    corpus = _two_manifestation_corpus()
    man_b = next(p for p in corpus.passages if p.manifestation_id == "man-B")
    revoked_anchor = man_b.anchor.anchor_id
    sor = DictRightsSource({"man-A": ControlFields(), "man-B": ControlFields()})
    sor.revoke("man-B")

    events = _stream(corpus, sor=sor)
    sources = next(e for e in events if isinstance(e, SourceSetEvent))
    assert revoked_anchor not in sources.anchor_ids  # dropped from disclosure
    claimed_anchors = {
        a for e in events if isinstance(e, VerifiedClaimEvent) for a in e.claim.citation_anchor_ids
    }
    assert claimed_anchors  # a surviving passage still answers
    assert revoked_anchor not in claimed_anchors  # revoked evidence never cited on the stream


def test_identical_request_streams_from_the_profile_keyed_cache(corpus: Corpus) -> None:
    cache = AnswerCache()
    first = _stream(corpus, cache=cache)
    first_claims = [e.claim.text for e in first if isinstance(e, VerifiedClaimEvent)]
    assert first_claims and len(cache) == 1

    second = _stream(corpus, cache=cache)
    second_claims = [e.claim.text for e in second if isinstance(e, VerifiedClaimEvent)]
    assert second_claims == first_claims  # the cached, already-verified claims, re-emitted
    assert len(cache) == 1  # no second entry — served from cache
