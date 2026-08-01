"""Identity — buy authN, own authZ (ADR-021).

Authentication (SSO/SAML/OIDC, SCIM, MFA) is bought from a managed B2B provider
(WorkOS-class) in production; that vendor sits behind the ``IdentityProvider`` Protocol so
picking it is a config swap (open question #14). ``InMemoryIdentityProvider`` is the
self-hosted/fallback arm (Keycloak/Ory-class) — it is what dev and the test suite run
against, and it is a real, complete implementation of the interface, not a stub.

*Authorisation* is ours and stays here: tenant-scoped RBAC mapping the P1 personas. An
``Identity`` is the authenticated who — user, tenant, and roles — and is the sole input to
the Entitlements service from the identity side.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

# The five personas as tenant-scoped RBAC roles (ADR-021). Designed ReBAC-ready, ships RBAC.
Role = Literal[
    "reader",
    "researcher",
    "librarian",
    "tenant-admin",
    "platform-admin",
]


@dataclass(frozen=True, slots=True)
class Identity:
    """An authenticated principal: who they are, which tenant, what roles they hold."""

    user_id: str
    tenant_id: str
    roles: frozenset[Role]

    def has_role(self, role: Role) -> bool:
        return role in self.roles

    @property
    def is_platform_admin(self) -> bool:
        return "platform-admin" in self.roles


@runtime_checkable
class IdentityProvider(Protocol):
    """Resolves an opaque session/bearer token into an ``Identity`` (ADR-021).

    Production binds this to the managed IdP; the interface never exposes vendor types, so
    the resolved ``Identity`` is identical regardless of who authenticated the user.
    """

    def authenticate(self, session_token: str) -> Identity: ...


class UnknownSessionError(LookupError):
    """Raised when a session token resolves to no known principal."""


class InMemoryIdentityProvider:
    """Self-hosted/fallback ``IdentityProvider`` for dev + tests (ADR-021 fallback arm)."""

    def __init__(self) -> None:
        self._by_token: dict[str, Identity] = {}

    def register(self, session_token: str, identity: Identity) -> Identity:
        """Bind a session token to an identity; returns the identity for convenience."""
        self._by_token[session_token] = identity
        return identity

    def authenticate(self, session_token: str) -> Identity:
        try:
            return self._by_token[session_token]
        except KeyError as exc:
            raise UnknownSessionError(session_token) from exc
