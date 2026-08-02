"""The full AI serving path: route -> retrieve -> SoR re-check -> cache -> generate -> gate (M7)."""

from __future__ import annotations

from policy_api.access.entitlements import ControlFields
from policy_api.generation.boundary import DictRightsSource, RightsSource
from policy_api.generation.cache import AnswerCache
from policy_api.generation.pipeline import AiAnswer, answer_query
from policy_api.generation.testing import EchoFirstPassageGenerator
from policy_api.retrieval.testing import Corpus, entitlement_for


def _answer(
    corpus: Corpus, *, cache: AnswerCache | None = None, sor: RightsSource | None = None
) -> AiAnswer:
    return answer_query(
        "fiscal deficit percent of GDP",
        entitlement=entitlement_for(),
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        control_fields_by_id=corpus.control_fields_by_id,
        generator=EchoFirstPassageGenerator(),
        cache=cache,
        sor=sor,
        top_k=3,
    )


def test_answerable_query_returns_a_cited_verified_answer(corpus: Corpus) -> None:
    result = _answer(corpus)
    assert not result.answer.abstained
    claim = result.answer.claims[0]
    assert claim.citation_anchor_ids  # cites a real closure anchor
    assert claim.confidence is not None  # gate-derived confidence surfaced (ADR-047)
    assert result.route.route == "single_pass"


def test_second_identical_request_is_served_from_cache(corpus: Corpus) -> None:
    cache = AnswerCache()
    first = _answer(corpus, cache=cache)
    assert not first.cache_hit
    second = _answer(corpus, cache=cache)
    assert second.cache_hit


def test_sor_revocation_at_the_boundary_forces_abstention(corpus: Corpus) -> None:
    # Every corpus passage shares one manifestation; revoking it empties the evidence set.
    manifestation = corpus.passages[0].manifestation_id
    sor = DictRightsSource({manifestation: ControlFields()})
    answered = _answer(corpus, sor=sor)
    assert not answered.answer.abstained

    sor.revoke(manifestation)
    revoked = _answer(corpus, sor=sor)
    assert revoked.answer.abstained
    assert revoked.sor_dropped_ids  # the boundary recorded what it dropped
