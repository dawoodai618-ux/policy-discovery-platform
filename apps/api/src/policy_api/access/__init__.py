"""Access-correctness foundation — Chain A (ADR-012/020/021/022/038/039).

This is the load-bearing substrate the M1 slice skipped: the *one* place access is
computed (``entitlements``) and the two independent layers that enforce it — mandatory
predicate profiles applied by callers, and Postgres RLS as the database backstop (``db``).

Import surface is deliberately small; the concrete identity vendor, plan catalogue, and
DB engine all sit behind interfaces so they are config swaps, not rewrites (ADR-021/030).
"""

from policy_api.access.entitlements import (
    ControlFields,
    Entitlement,
    EntitlementsService,
    Path,
    PredicateProfile,
)
from policy_api.access.identity import (
    Identity,
    IdentityProvider,
    InMemoryIdentityProvider,
    Role,
)
from policy_api.access.plans import Plan
from policy_api.access.token import RequestToken, session_context

__all__ = [
    "ControlFields",
    "Entitlement",
    "EntitlementsService",
    "Identity",
    "IdentityProvider",
    "InMemoryIdentityProvider",
    "Path",
    "Plan",
    "PredicateProfile",
    "RequestToken",
    "Role",
    "session_context",
]
