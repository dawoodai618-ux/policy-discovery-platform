"""Predicate-profile unit truth table — the atom the G1/G2 gates rest on (ADR-012/038).

``PredicateProfile.permits`` is a pure function of (allowed scopes, plan ceiling, path
demand) × (a unit's control fields). These tests pin its edges directly, independent of
how the Entitlements service assembles a profile.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import ControlFields, PredicateProfile
from policy_schema.models import SHARED, Anchor, Passage

pytestmark = pytest.mark.g2  # entitlement-correctness gate (ADR-022/031)

ALLOWED = frozenset({SHARED, "tenant-a"})


def _profile(**kw: object) -> PredicateProfile:
    base: dict[str, object] = dict(
        path="search",
        allowed_tenant_scopes=ALLOWED,
        granted_visibility="full_text",
        required_visibility="metadata_only",
    )
    base.update(kw)
    return PredicateProfile(**base)  # type: ignore[arg-type]


def test_unavailable_profile_permits_nothing() -> None:
    prof = _profile(available=False)
    assert prof.permits(ControlFields(tenant_scope=SHARED)) is False


def test_tenant_out_of_scope_refused() -> None:
    prof = _profile()
    assert prof.permits(ControlFields(tenant_scope="tenant-z")) is False


def test_visibility_floor_enforced() -> None:
    read = _profile(path="read", required_visibility="full_text")
    assert read.permits(ControlFields(tenant_scope=SHARED, visibility="full_text")) is True
    assert read.permits(ControlFields(tenant_scope=SHARED, visibility="abstract_only")) is False


def test_plan_ceiling_lowers_effective_visibility() -> None:
    # Plan pays for abstract_only; even a full_text unit reads only at abstract_only.
    capped = _profile(
        path="read", granted_visibility="abstract_only", required_visibility="full_text"
    )
    assert capped.permits(ControlFields(tenant_scope=SHARED, visibility="full_text")) is False


def test_ai_derivative_and_redistribution_flags() -> None:
    ai = _profile(path="ai_generate", required_visibility="full_text", require_ai_derivative=True)
    cf_yes = ControlFields(tenant_scope=SHARED, may_generate_ai_derivative=True)
    cf_no = ControlFields(tenant_scope=SHARED, may_generate_ai_derivative=False)
    assert ai.permits(cf_yes) is True
    assert ai.permits(cf_no) is False

    extract = _profile(
        path="extract",
        required_visibility="full_text",
        require_ai_derivative=True,
        require_redistribution=True,
    )
    assert (
        extract.permits(
            ControlFields(
                tenant_scope=SHARED, may_generate_ai_derivative=True, redistribution_allowed=False
            )
        )
        is False
    )
    assert (
        extract.permits(
            ControlFields(
                tenant_scope=SHARED, may_generate_ai_derivative=True, redistribution_allowed=True
            )
        )
        is True
    )


def test_filter_drops_forbidden_passages() -> None:
    prof = _profile()

    def _p(pid: str, scope: str) -> Passage:
        return Passage(
            id=pid,
            manifestation_id="m",
            parse_version=1,
            kind="paragraph",
            text="x",
            anchor=Anchor("m", 1, 1, 0, 1, "s"),
            tenant_scope=scope,
        )

    passages = [_p("keep-shared", SHARED), _p("keep-a", "tenant-a"), _p("drop-b", "tenant-b")]
    kept = {p.id for p in prof.filter(passages)}
    assert kept == {"keep-shared", "keep-a"}
