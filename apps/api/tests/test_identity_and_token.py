"""Identity resolution + request-token/session-context — server-set, not client-set.

Covers ADR-021 (the identity abstraction resolves a token to a principal) and the
ADR-020/022/039 property that the DB session context is sourced from the authenticated
entitlement, so a client cannot claim another tenant.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import BASELINE_PLAN, EntitlementsService
from policy_api.access.identity import (
    Identity,
    InMemoryIdentityProvider,
    UnknownSessionError,
)
from policy_api.access.token import (
    ENTITLEMENTS_GUC,
    TENANT_GUC,
    RequestToken,
    session_context,
)


def _identity(tenant: str = "tenant-a") -> Identity:
    return Identity(user_id=f"u@{tenant}", tenant_id=tenant, roles=frozenset({"researcher"}))


def test_identity_provider_resolves_and_rejects() -> None:
    idp = InMemoryIdentityProvider()
    idp.register("sess-1", _identity("tenant-a"))
    resolved = idp.authenticate("sess-1")
    assert resolved.tenant_id == "tenant-a"
    assert resolved.has_role("researcher")
    with pytest.raises(UnknownSessionError):
        idp.authenticate("nope")


def test_session_context_comes_from_entitlement_not_client() -> None:
    svc = EntitlementsService(plans={}, default_plan=BASELINE_PLAN)
    ent = svc.resolve(_identity("tenant-a"))
    ctx = session_context(ent)
    # The tenant the DB session will trust is the authenticated identity's, full stop —
    # there is no client-supplied input to session_context to override it.
    assert ctx[TENANT_GUC] == "tenant-a"
    assert ctx[ENTITLEMENTS_GUC] == ent.plan_id


def test_request_token_carries_entitlement_and_tracks_expiry() -> None:
    svc = EntitlementsService(plans={}, default_plan=BASELINE_PLAN)
    ent = svc.resolve(_identity("tenant-a"), now=1000.0, ttl_seconds=300.0)
    token = RequestToken.mint(ent)
    assert token.entitlement is ent
    assert token.is_expired(1000.0) is False
    assert token.is_expired(1300.0) is True
    assert token.token_id  # opaque, present
