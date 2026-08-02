"""M8 SCIM provisioning + tenant-admin: onboarding, seats, roles, deactivation (ADR-021/023)."""

from __future__ import annotations

import pytest
from policy_api.access.identity import InMemoryIdentityProvider
from policy_api.saas.provisioning import ScimProvisioner, SeatLimitExceededError

TENANT = "external-tenant"


def _provisioner(seat_limit: int | None = None) -> ScimProvisioner:
    return ScimProvisioner(
        tenant_id=TENANT, provider=InMemoryIdentityProvider(), seat_limit=seat_limit
    )


def test_provisioned_user_can_authenticate_with_resolved_roles() -> None:
    p = _provisioner()
    user = p.provision_user("alice", ["researcher"], session_token="tok-alice")
    identity = p.provider.authenticate("tok-alice")
    assert identity.user_id == "alice"
    assert identity.tenant_id == TENANT
    assert identity.has_role("researcher")
    assert user.active is True


def test_deactivated_user_cannot_authenticate() -> None:
    p = _provisioner()
    p.provision_user("bob", ["reader"], session_token="tok-bob")
    assert p.can_authenticate("tok-bob") is True
    p.deactivate_user("bob")
    assert p.can_authenticate("tok-bob") is False
    assert p.is_active("bob") is False


def test_deactivation_is_idempotent() -> None:
    p = _provisioner()
    p.provision_user("bob", ["reader"])
    p.deactivate_user("bob")
    p.deactivate_user("bob")  # no raise on repeat
    assert p.is_active("bob") is False


def test_seat_limit_refuses_extra_active_user() -> None:
    p = _provisioner(seat_limit=2)
    p.provision_user("u1", ["reader"])
    p.provision_user("u2", ["reader"])
    with pytest.raises(SeatLimitExceededError):
        p.provision_user("u3", ["reader"])


def test_deactivation_frees_a_seat() -> None:
    p = _provisioner(seat_limit=1)
    p.provision_user("u1", ["reader"])
    with pytest.raises(SeatLimitExceededError):
        p.provision_user("u2", ["reader"])
    p.deactivate_user("u1")
    # A freed seat lets the next user on — seat budget is over *active* users.
    p.provision_user("u2", ["reader"])
    assert p.is_active("u2") is True


def test_role_update_reflows_to_entitlement_input() -> None:
    p = _provisioner()
    p.provision_user("carol", ["reader"], session_token="tok-carol")
    p.update_roles("carol", ["librarian", "tenant-admin"])
    identity = p.provider.authenticate("tok-carol")
    assert identity.has_role("librarian")
    assert identity.has_role("tenant-admin")
    assert not identity.has_role("reader")
