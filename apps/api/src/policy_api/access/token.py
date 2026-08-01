"""Request token + DB session context — the server-set bridge to enforcement (ADR-020/022).

A resolved :class:`~policy_api.access.entitlements.Entitlement` is stamped into a
short-lived **request token**; retrieval and the DB session read the token rather than
recomputing rights. The token bounds a *request*, not a job — long-running work
revalidates instead of trusting a captured token (ADR-039).

:func:`session_context` derives the ``SET LOCAL app.*`` values Postgres RLS keys off
**from the entitlement's authenticated identity, never from client input** — this is what
makes "a client cannot claim another tenant" a structural property rather than a check.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from policy_api.access.entitlements import Entitlement

# Postgres session GUCs the RLS policies read (ADR-020).
TENANT_GUC = "app.tenant_id"
ENTITLEMENTS_GUC = "app.entitlements"


@dataclass(frozen=True, slots=True)
class RequestToken:
    """An opaque, short-lived carrier of a resolved entitlement.

    In production this is a signed token from the gateway; here it wraps the entitlement
    in-process. The entitlement is the payload — callers pull predicates from it and never
    re-derive access.
    """

    token_id: str
    entitlement: Entitlement = field(repr=False)

    @classmethod
    def mint(cls, entitlement: Entitlement) -> RequestToken:
        return cls(token_id=uuid.uuid4().hex, entitlement=entitlement)

    def is_expired(self, now: float | None = None) -> bool:
        return self.entitlement.is_expired(now)


def session_context(entitlement: Entitlement) -> dict[str, str]:
    """The ``SET LOCAL`` name→value map for a tenant-scoped DB session (ADR-020).

    Sourced entirely from the authenticated identity inside the entitlement, so no client
    can inject a foreign ``tenant_id`` into the session RLS trusts.
    """
    return {
        TENANT_GUC: entitlement.identity.tenant_id,
        ENTITLEMENTS_GUC: entitlement.plan_id,
    }
