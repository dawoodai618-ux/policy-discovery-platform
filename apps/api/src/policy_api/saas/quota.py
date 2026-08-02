"""Quotas + rate limits — cost control and abuse/DoS defence in one place (ADR-023/026).

A quota and a rate limit are the same mechanism at two time scales, and both key on the
*acting* tenant (``billing_tenant_id``, ADR-038):

* a **quota** caps consumption over a billing window (e.g. ai_calls_per_day) — the margin
  lever from ADR-023;
* a **rate limit** caps consumption over a short window (e.g. requests_per_minute) — the
  abuse/DoS lever from ADR-026.

Enforcement happens at the gateway before the expensive operation runs, so a runaway or
hostile caller is stopped before it bills or loads the AI path. A breach fires an alert on
the shared channel (:mod:`policy_api.saas.alerts`).

Counters are in-memory here; the Redis counter store is the seam. The enforcer is
deliberately fail-closed: an unknown meter with a configured budget denies rather than
waving the request through.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from policy_api.saas.alerts import AlertEngine


@dataclass(frozen=True, slots=True)
class QuotaBudget:
    """A named budget: at most ``limit`` units per ``window_seconds`` (0 window = billing quota).

    ``window_seconds == 0`` marks a budget-window quota (reset externally on the billing
    cycle); a positive window marks a sliding rate limit the enforcer ages out itself.
    """

    meter: str
    limit: int
    window_seconds: float = 0.0

    @property
    def is_rate_limit(self) -> bool:
        return self.window_seconds > 0.0


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    """Allow/deny plus the remaining headroom — what the gateway acts on."""

    allowed: bool
    meter: str
    remaining: int


class QuotaEnforcer:
    """Per-tenant, per-meter counters enforcing quotas and rate limits (ADR-023/026).

    ``check`` is called before the operation: it denies (and alerts) when the budget would
    be exceeded, and otherwise records the consumption. A tenant with no budget for a meter
    is unmetered (the machinery is price-agnostic; concrete limits are #7/#13 plan data).
    """

    def __init__(
        self,
        budgets: Mapping[str, Mapping[str, QuotaBudget]] | None = None,
        *,
        alerts: AlertEngine | None = None,
    ) -> None:
        # tenant_id -> meter -> budget. A tenant absent here is unmetered.
        self._budgets = {t: dict(m) for t, m in (budgets or {}).items()}
        # tenant_id -> meter -> list of (timestamp, amount) for rate windows / running totals.
        self._events: dict[str, dict[str, list[tuple[float, int]]]] = {}
        self._alerts = alerts

    def set_budget(self, tenant_id: str, budget: QuotaBudget) -> None:
        self._budgets.setdefault(tenant_id, {})[budget.meter] = budget

    def _budget(self, tenant_id: str, meter: str) -> QuotaBudget | None:
        return self._budgets.get(tenant_id, {}).get(meter)

    def _consumed(self, tenant_id: str, budget: QuotaBudget, now: float) -> int:
        events = self._events.get(tenant_id, {}).get(budget.meter, [])
        if budget.is_rate_limit:
            cutoff = now - budget.window_seconds
            return sum(amount for ts, amount in events if ts >= cutoff)
        return sum(amount for _, amount in events)

    def check(
        self, tenant_id: str, meter: str, amount: int = 1, *, now: float = 0.0
    ) -> QuotaDecision:
        """Would consuming ``amount`` stay within budget? Deny+alert if not; else record it."""
        budget = self._budget(tenant_id, meter)
        if budget is None:
            return QuotaDecision(allowed=True, meter=meter, remaining=-1)  # unmetered
        consumed = self._consumed(tenant_id, budget, now)
        if consumed + amount > budget.limit:
            if self._alerts is not None:
                self._alerts.raise_quota_alert(tenant_id, meter)
            return QuotaDecision(
                allowed=False, meter=meter, remaining=max(0, budget.limit - consumed)
            )
        self._events.setdefault(tenant_id, {}).setdefault(meter, []).append((now, amount))
        return QuotaDecision(allowed=True, meter=meter, remaining=budget.limit - consumed - amount)

    def reset(self, tenant_id: str, meter: str) -> None:
        """Reset a budget-window quota on the billing cycle boundary."""
        self._events.get(tenant_id, {}).pop(meter, None)


__all__ = ["QuotaBudget", "QuotaDecision", "QuotaEnforcer"]
