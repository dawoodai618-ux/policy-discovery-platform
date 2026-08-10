"""The M8 SaaS controls compose around the serving path (ADR-023/038/049).

Metering, quotas and Art. 50 disclosure are each unit-tested in isolation, but nothing pinned that
they *compose* into one request lifecycle: quota-check (fail-closed) -> generate -> meter
(idempotent, attributed to the acting tenant) -> disclose. The BFF/gateway that wires this is a
transport seam, so this test stands in for it over the in-memory seams — the place a mis-wiring of
attribution or double-billing would surface. It is end-to-end across ``saas`` and ``generation``.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import Entitlement
from policy_api.generation.pipeline import AiAnswer, answer_query
from policy_api.generation.testing import EchoFirstPassageGenerator
from policy_api.retrieval.testing import Corpus, entitlement_for
from policy_api.saas.disclosure import mark_answer
from policy_api.saas.metering import OP_AI_ANSWER, UsageEvent, UsageMeter
from policy_api.saas.quota import QuotaBudget, QuotaEnforcer

pytestmark = pytest.mark.g2  # attribution/entitlement correctness across the lifecycle (ADR-038)

_QUERY = "fiscal deficit percent of GDP"
_METER = "ai_calls_per_day"


def _generate(corpus: Corpus, entitlement: Entitlement) -> AiAnswer:
    return answer_query(
        _QUERY,
        entitlement=entitlement,
        embedder=corpus.embedder,
        vectors=corpus.vectors,
        lexical=corpus.lexical,
        metadata=corpus.metadata,
        control_fields_by_id=corpus.control_fields_by_id,
        generator=EchoFirstPassageGenerator(),
        top_k=3,
    )


def test_lifecycle_checks_quota_generates_meters_and_discloses(corpus: Corpus) -> None:
    # Tenant B asks an AI question over the SHARED corpus — the case that must bill B, not `shared`.
    entitlement = entitlement_for(tenant_id="tenant-b")
    enforcer = QuotaEnforcer()
    enforcer.set_budget("tenant-b", QuotaBudget(meter=_METER, limit=5))
    meter = UsageMeter()

    # 1) Gateway pre-check on the acting tenant, before the expensive path runs.
    decision = enforcer.check(entitlement.billing_tenant_id, _METER)
    assert decision.allowed

    # 2) Serve.
    result = _generate(corpus, entitlement)
    assert not result.answer.abstained

    # 3) Meter — attributed to the acting tenant (ADR-038), the content scope is only auditability.
    event = UsageEvent.for_operation(
        entitlement,
        idempotency_key="req-1",
        operation=OP_AI_ANSWER,
        tenant_scope_accessed="shared",
    )
    assert meter.record(event)
    # A retried request with the same key must not double-bill.
    assert not meter.record(
        UsageEvent.for_operation(entitlement, idempotency_key="req-1", operation=OP_AI_ANSWER)
    )
    assert meter.usage_by_tenant() == {"tenant-b": 1}  # billed to B, never to `shared`

    # 4) Disclose — the Art. 50 marking rides the verified answer.
    disclosed = mark_answer(result.answer, model_version=EchoFirstPassageGenerator().version)
    assert disclosed.disclosure.ai_generated


def test_lifecycle_fails_closed_when_quota_is_exhausted(corpus: Corpus) -> None:
    entitlement = entitlement_for(tenant_id="tenant-b")
    enforcer = QuotaEnforcer()
    enforcer.set_budget("tenant-b", QuotaBudget(meter=_METER, limit=1))
    meter = UsageMeter()

    assert enforcer.check("tenant-b", _METER).allowed  # first consumes the only unit
    served = _generate(corpus, entitlement)
    meter.record(
        UsageEvent.for_operation(entitlement, idempotency_key="req-1", operation=OP_AI_ANSWER)
    )
    assert not served.answer.abstained

    # Second request is denied at the gate — the AI path never runs, nothing is metered.
    denied = enforcer.check("tenant-b", _METER)
    assert not denied.allowed
    assert len(meter) == 1  # no metering for a request that was refused before serving
