"""M8 cost model: routed per-answer cost, margin reconciliation, per-tenant dashboards.

ADR-032/033/038.

The "done when" this file pins down: the metered price provably reconciles above routed
per-answer cost with margin, and a heavy-AI tenant is visible on its own dashboard line,
not subsidised into shared overhead.
"""

from __future__ import annotations

from policy_api.saas.cost import CostModel, reconcile
from policy_api.saas.metering import OP_AI_ANSWER, UsageEvent

TENANT_HEAVY = "tenant-heavy"
TENANT_LIGHT = "tenant-light"


def _answer(
    tenant: str, key: str, *, model: str, in_tok: int, out_tok: int, cache: bool = False
) -> UsageEvent:
    return UsageEvent(
        idempotency_key=key,
        billing_tenant_id=tenant,
        operation=OP_AI_ANSWER,
        quantity=1,
        input_tokens=in_tok,
        output_tokens=out_tok,
        model=model,
        cache_hit=cache,
    )


# --- routed cost + levers -------------------------------------------------------------


def test_opus_answer_cost_in_expected_band() -> None:
    """A typical Opus answer (~5k in, ~1k out) sits in the ~$0.04-0.08 band (CLAUDE.md)."""
    cost = CostModel().event_cost(
        _answer(TENANT_HEAVY, "a", model="claude-opus-4-8", in_tok=5000, out_tok=1000)
    )
    # 5000 * 5/1e6 + 1000 * 25/1e6 = 0.025 + 0.025 = 0.05
    assert abs(cost - 0.05) < 1e-9


def test_haiku_and_cache_are_cheaper_levers() -> None:
    model = CostModel()
    opus = model.event_cost(
        _answer(TENANT_HEAVY, "o", model="claude-opus-4-8", in_tok=5000, out_tok=1000)
    )
    haiku = model.event_cost(
        _answer(TENANT_HEAVY, "h", model="claude-haiku-4-5", in_tok=5000, out_tok=1000)
    )
    cached = model.event_cost(
        _answer(TENANT_HEAVY, "c", model="claude-opus-4-8", in_tok=5000, out_tok=1000, cache=True)
    )
    # Routing to Haiku and hitting the cache both lower cost without touching correctness.
    assert haiku < opus
    assert cached < opus


def test_unpriced_model_raises_not_silently_free() -> None:
    import pytest

    with pytest.raises(KeyError):
        CostModel().event_cost(
            _answer(TENANT_HEAVY, "x", model="mystery-model", in_tok=10, out_tok=10)
        )


# --- reconciliation: price above cost with margin -------------------------------------


def test_price_reconciles_above_cost_with_margin() -> None:
    cost = CostModel().event_cost(
        _answer(TENANT_HEAVY, "a", model="claude-opus-4-8", in_tok=5000, out_tok=1000)
    )
    # A 2-3x markup bundled as credits (CLAUDE.md cost model) clears the 2x floor.
    r = reconcile(
        billing_tenant_id=TENANT_HEAVY,
        routed_cost=cost,
        metered_price=cost * 3,
        required_margin=2.0,
    )
    assert r.reconciles is True
    assert r.gross_margin > 0.6


def test_price_below_margin_floor_fails_reconciliation() -> None:
    cost = 0.05
    r = reconcile(
        billing_tenant_id=TENANT_HEAVY,
        routed_cost=cost,
        metered_price=cost * 1.5,
        required_margin=2.0,
    )
    assert r.reconciles is False  # 1.5x does not clear the 2x floor


# --- per-tenant dashboard: heavy tenant is not subsidised -----------------------------


def test_heavy_ai_tenant_visible_on_own_line() -> None:
    events = [
        _answer(TENANT_HEAVY, f"h{i}", model="claude-opus-4-8", in_tok=8000, out_tok=2000)
        for i in range(20)
    ] + [_answer(TENANT_LIGHT, "l0", model="claude-haiku-4-5", in_tok=1000, out_tok=200)]
    by_tenant = CostModel().cost_by_tenant(events)
    # Both tenants appear on their own line; the heavy tenant's cost is attributed to it,
    # not diluted across the shared corpus it queried.
    assert set(by_tenant) == {TENANT_HEAVY, TENANT_LIGHT}
    assert by_tenant[TENANT_HEAVY] > by_tenant[TENANT_LIGHT] * 10
    assert "shared" not in by_tenant
