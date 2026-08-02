"""SCIM provisioning + tenant-admin — own authZ over bought authN at scale (ADR-021/023).

Institutional buyers require SSO/SCIM for procurement, so an external tenant is onboarded by
its own tenant-admin provisioning users through SCIM rather than by us creating accounts. The
managed IdP (WorkOS-class) performs authentication; this module owns the parts that are ours:

* **Provisioning** — create/update/deactivate a user, mapped onto the ADR-021
  ``IdentityProvider`` abstraction so the vendor is a config swap (open #14). Deactivation
  is immediate and idempotent: a de-provisioned user can no longer authenticate.
* **Seat enforcement** — the ``seats`` quota from the plan (ADR-023) caps active users; the
  N+1th provisioning attempt is refused, which is the seat-based half of the hybrid model.
* **Role assignment** — SCIM group → tenant-scoped RBAC role (ADR-021). Roles are the sole
  identity-side input to the Entitlements service, so provisioning here feeds authorization
  there without either re-deriving the other.

The SCIM HTTP endpoint and the WorkOS directory are seams; the provisioning *contract* — who
may be active, with which roles, under which seat budget — is real and enforced here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from policy_api.access.identity import (
    Identity,
    InMemoryIdentityProvider,
    Role,
    UnknownSessionError,
)


class SeatLimitExceededError(RuntimeError):
    """Raised when provisioning a user would exceed the tenant's seat quota (ADR-023)."""


@dataclass(slots=True)
class ProvisionedUser:
    """A tenant-directory record. ``active`` gates authentication; deactivation is a soft state."""

    user_id: str
    tenant_id: str
    roles: frozenset[Role]
    session_token: str
    active: bool = True


@dataclass(slots=True)
class ScimProvisioner:
    """Tenant-scoped SCIM provisioning over the ADR-021 identity abstraction (ADR-021/023).

    One provisioner serves one tenant; ``seat_limit is None`` means unmetered seats (concrete
    limits are plan data, #7/#13). Registering an active user binds its session token in the
    identity provider so it can authenticate; deactivating unbinds it.
    """

    tenant_id: str
    provider: InMemoryIdentityProvider
    seat_limit: int | None = None
    _users: dict[str, ProvisionedUser] = field(default_factory=dict)

    @property
    def active_seat_count(self) -> int:
        return sum(1 for u in self._users.values() if u.active)

    def provision_user(
        self, user_id: str, roles: Iterable[Role], *, session_token: str | None = None
    ) -> ProvisionedUser:
        """Create or reactivate a user; enforce the seat budget; bind them for authentication."""
        existing = self._users.get(user_id)
        would_add_seat = existing is None or not existing.active
        if (
            would_add_seat
            and self.seat_limit is not None
            and self.active_seat_count >= self.seat_limit
        ):
            raise SeatLimitExceededError(
                f"tenant {self.tenant_id!r} at seat limit {self.seat_limit}"
            )
        token = session_token or f"sess-{self.tenant_id}-{user_id}"
        identity = Identity(user_id=user_id, tenant_id=self.tenant_id, roles=frozenset(roles))
        record = ProvisionedUser(
            user_id=user_id,
            tenant_id=self.tenant_id,
            roles=identity.roles,
            session_token=token,
            active=True,
        )
        self._users[user_id] = record
        self.provider.register(token, identity)
        return record

    def update_roles(self, user_id: str, roles: Iterable[Role]) -> ProvisionedUser:
        """Re-map a user's SCIM groups to RBAC roles; re-binds the identity the IdP resolves."""
        record = self._require(user_id)
        record.roles = frozenset(roles)
        self.provider.register(
            record.session_token,
            Identity(user_id=user_id, tenant_id=self.tenant_id, roles=record.roles),
        )
        return record

    def deactivate_user(self, user_id: str) -> ProvisionedUser:
        """Deactivate a user: they can no longer authenticate, and the seat frees (idempotent)."""
        record = self._require(user_id)
        record.active = False
        # Unbind the session so the IdP no longer resolves it — de-provisioning is immediate.
        self.provider._by_token.pop(record.session_token, None)  # noqa: SLF001 - fallback provider internals
        return record

    def is_active(self, user_id: str) -> bool:
        record = self._users.get(user_id)
        return record is not None and record.active

    def can_authenticate(self, session_token: str) -> bool:
        try:
            self.provider.authenticate(session_token)
            return True
        except UnknownSessionError:
            return False

    def _require(self, user_id: str) -> ProvisionedUser:
        try:
            return self._users[user_id]
        except KeyError as exc:
            raise UnknownSessionError(user_id) from exc


__all__ = ["ProvisionedUser", "ScimProvisioner", "SeatLimitExceededError"]
