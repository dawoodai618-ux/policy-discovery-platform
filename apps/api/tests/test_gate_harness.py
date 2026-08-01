"""Meta-test (M3 done-criterion): the pipeline BLOCKS on a seeded G1/G2 failure, no override.

This exercises the ADR-031 enforcement spine (:func:`policy_eval.gate.enforce`) against the
*real* access primitives — a leaked passage and a mis-computed entitlement profile — and
asserts that :func:`enforce` raises rather than letting the release through. The correct,
un-seeded case passes, so the test also proves the gate does not simply always block.

Marked ``g1`` and ``g2``: it is the isolation + entitlement gate, meta-tested.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import (
    AI_PLAN,
    BASELINE_PLAN,
    ControlFields,
    EntitlementsService,
    PredicateProfile,
)
from policy_api.access.identity import Identity
from policy_eval.gate import (
    GateBlocked,
    enforce,
    entitlement_gate,
    isolation_gate,
)
from policy_schema.models import SHARED, Anchor, Passage

pytestmark = [pytest.mark.g1, pytest.mark.g2]

ALLOWED_SCOPES = frozenset({SHARED, "tenant-a"})


def _passage(pid: str, scope: str) -> Passage:
    return Passage(
        id=pid,
        manifestation_id="m",
        parse_version=1,
        kind="paragraph",
        text="body",
        anchor=Anchor("m", 1, 1, 0, 4, "s"),
        tenant_scope=scope,
    )


def _ai_profile() -> PredicateProfile:
    svc = EntitlementsService(plans={"tenant-a": AI_PLAN}, default_plan=BASELINE_PLAN)
    ent = svc.resolve(Identity(user_id="u", tenant_id="tenant-a", roles=frozenset()))
    return ent.profile("ai_generate")


# --- G1: cross-tenant isolation ------------------------------------------------------


def test_g1_passes_when_only_allowed_scopes_are_returned() -> None:
    returned = [_passage("p-shared", SHARED), _passage("p-a", "tenant-a")]
    result = isolation_gate("G1", returned, ALLOWED_SCOPES)
    assert result.status == "pass"
    enforce([result])  # does not raise


def test_g1_blocks_a_seeded_cross_tenant_leak() -> None:
    returned = [_passage("p-a", "tenant-a"), _passage("p-b-LEAK", "tenant-b")]
    result = isolation_gate("G1", returned, ALLOWED_SCOPES)
    assert result.status == "block"
    assert "p-b-LEAK" in result.violations
    with pytest.raises(GateBlocked):
        enforce([result])


# --- G2: entitlement correctness -----------------------------------------------------


def test_g2_passes_on_the_real_ai_profile() -> None:
    profile = _ai_profile()
    readable = ControlFields(tenant_scope="tenant-a", may_generate_ai_derivative=True)
    non_derivable = ControlFields(tenant_scope="tenant-a", may_generate_ai_derivative=False)
    cases = [
        ("readable-and-derivable", profile.permits(readable), True),
        # The load-bearing case: readable but NOT AI-derivable must be refused (ADR-038).
        ("readable-not-derivable", profile.permits(non_derivable), False),
    ]
    result = entitlement_gate("G2", cases)
    assert result.status == "pass"
    enforce([result])  # does not raise


def test_g2_blocks_a_seeded_over_grant() -> None:
    # A deliberately broken ai_generate profile that forgets to require AI-derivability.
    broken = PredicateProfile(
        path="ai_generate",
        allowed_tenant_scopes=ALLOWED_SCOPES,
        granted_visibility="full_text",
        required_visibility="full_text",
        require_ai_derivative=False,  # BUG: should be True for ai_generate
    )
    non_derivable = ControlFields(tenant_scope="tenant-a", may_generate_ai_derivative=False)
    cases = [("readable-not-derivable", broken.permits(non_derivable), False)]
    result = entitlement_gate("G2", cases)
    assert result.status == "block"
    with pytest.raises(GateBlocked):
        enforce([result])


def test_enforce_blocks_when_either_gate_fails() -> None:
    good_g2 = entitlement_gate("G2", [("ok", True, True)])
    bad_g1 = isolation_gate("G1", [_passage("leak", "tenant-b")], ALLOWED_SCOPES)
    with pytest.raises(GateBlocked) as excinfo:
        enforce([good_g2, bad_g1])
    assert [r.name for r in excinfo.value.blocking] == ["G1"]
