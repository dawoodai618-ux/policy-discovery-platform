"""M8 quota + rate-limit enforcement and breach alerts (ADR-023/026/033)."""

from __future__ import annotations

from policy_api.saas.alerts import AlertEngine, RecordingAlertSink
from policy_api.saas.quota import QuotaBudget, QuotaEnforcer

TENANT = "tenant-a"


def test_billing_quota_denies_over_limit_and_alerts() -> None:
    sink = RecordingAlertSink()
    enforcer = QuotaEnforcer(
        {TENANT: {"ai_calls_per_day": QuotaBudget(meter="ai_calls_per_day", limit=3)}},
        alerts=AlertEngine(sink=sink),
    )
    for _ in range(3):
        assert enforcer.check(TENANT, "ai_calls_per_day").allowed is True
    # The 4th call exceeds the daily budget: denied, and a quota alert fires.
    denied = enforcer.check(TENANT, "ai_calls_per_day")
    assert denied.allowed is False
    assert denied.remaining == 0
    assert [a.kind for a in sink.delivered] == ["quota"]


def test_rate_limit_ages_out_over_its_window() -> None:
    enforcer = QuotaEnforcer(
        {TENANT: {"rpm": QuotaBudget(meter="rpm", limit=2, window_seconds=60.0)}}
    )
    assert enforcer.check(TENANT, "rpm", now=0.0).allowed is True
    assert enforcer.check(TENANT, "rpm", now=1.0).allowed is True
    # A 3rd request inside the 60s window is throttled (abuse/DoS lever, ADR-026)...
    assert enforcer.check(TENANT, "rpm", now=2.0).allowed is False
    # ...but once the window has passed, the counter has aged out.
    assert enforcer.check(TENANT, "rpm", now=61.0).allowed is True


def test_unmetered_tenant_is_allowed() -> None:
    enforcer = QuotaEnforcer()  # no budgets configured (prices/limits are #7/#13)
    decision = enforcer.check(TENANT, "ai_calls_per_day")
    assert decision.allowed is True
    assert decision.remaining == -1  # sentinel: unmetered


def test_billing_cycle_reset_restores_headroom() -> None:
    enforcer = QuotaEnforcer(
        {TENANT: {"ai_calls_per_day": QuotaBudget(meter="ai_calls_per_day", limit=1)}}
    )
    assert enforcer.check(TENANT, "ai_calls_per_day").allowed is True
    assert enforcer.check(TENANT, "ai_calls_per_day").allowed is False
    enforcer.reset(TENANT, "ai_calls_per_day")
    assert enforcer.check(TENANT, "ai_calls_per_day").allowed is True
