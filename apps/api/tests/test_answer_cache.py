"""The answer cache is an entitlement-bearing store — its leak cases are G1 (ADR-048).

A cache keyed on the query alone serves tenant A's grounded answer (from A's private uploads or
licensed full text) to tenant B; keyed on tenant alone, it leaks within a tenant across plans. These
tests assert the ADR-048 key carries the resolved profile + billing tenant + version stamps, and
revocation reaches the answers already computed from a passage — not only the indexes.
"""

from __future__ import annotations

import pytest
from policy_api.generation.cache import AnswerCache, answer_cache_key
from policy_api.retrieval.testing import entitlement_for
from policy_schema.models import Answer, Claim

pytestmark = pytest.mark.g1  # cross-tenant isolation gate (ADR-020/048/031)

_ANSWER = Answer(abstained=False, claims=[Claim(text="cited", citation_anchor_ids=["a1"])])


def _key(*, query: str, tenant: str, ai: bool = True, index_version: int = 1) -> str:
    ent = entitlement_for(tenant_id=tenant, ai=ai)
    return answer_cache_key(
        query=query,
        billing_tenant_id=ent.billing_tenant_id,
        profile=ent.profile("ai_generate"),
        index_version=index_version,
        parse_version=1,
        generation_model_version="claude-opus-4-8@1",
    )


def test_same_query_same_profile_collides_deliberately() -> None:
    # Normalised query + identical profile + versions → the same key (a real, intended cache hit).
    assert _key(query="What is the deficit?", tenant="t1") == _key(
        query="  what is   the DEFICIT? ", tenant="t1"
    )


def test_cross_tenant_keys_never_collide() -> None:
    # The poisoning case: tenant B must never read tenant A's cached answer.
    cache = AnswerCache()
    cache.put(_key(query="q", tenant="tenant-a"), _ANSWER, manifestation_ids=["m1"])
    assert cache.get(_key(query="q", tenant="tenant-b")) is None


def test_cross_plan_keys_never_collide_within_a_tenant() -> None:
    # The ADR-038 case: two users in one tenant on different plans have different entitlements.
    assert _key(query="q", tenant="t1", ai=True) != _key(query="q", tenant="t1", ai=False)


def test_version_stamps_are_key_material() -> None:
    assert _key(query="q", tenant="t1", index_version=1) != _key(
        query="q", tenant="t1", index_version=2
    )


def test_revocation_invalidates_cached_answers_by_manifestation() -> None:
    cache = AnswerCache()
    key = _key(query="q", tenant="t1")
    cache.put(key, _ANSWER, manifestation_ids=["m1", "m2"])
    assert cache.get(key) is _ANSWER

    # ADR-039 revocation of a source document reaches the answer, not only the indexes.
    dropped = cache.invalidate_manifestation("m1")
    assert dropped == 1
    assert cache.get(key) is None


def test_no_semantic_lookup_exists() -> None:
    # ADR-048(b): there is deliberately no similarity/near-miss lookup to defeat key isolation.
    cache = AnswerCache()
    assert not hasattr(cache, "search")
    assert not hasattr(cache, "nearest")
