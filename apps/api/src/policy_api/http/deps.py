"""Authentication → identity → entitlement, the only way a request acquires access (ADR-020/022).

This is the single most security-load-bearing file in the transport, because it is where a request
stops being anonymous bytes and becomes a scoped, entitled caller. One rule governs it:

    **The tenant is derived from the authenticated session. It is never read from the request.**

Not from a body field, not from a query parameter, not from a header. ADR-020 puts the DB session
context under server control for exactly this reason, and the same logic applies one layer up: if a
caller could name its own tenant, RLS would faithfully enforce a lie. Request models in
``schemas.py`` therefore have no tenant field at all — the shape of the API makes the attack
unrepresentable rather than merely rejected.

The entitlement is resolved **once** here and handed downstream verbatim. Nothing further down
re-derives it (ADR-022), so retrieval, generation, the cache key and metering all reason about the
same decision — the property the profile-keyed cache (ADR-048) depends on for correctness.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from policy_api.access.entitlements import Entitlement
from policy_api.access.identity import Identity, UnknownSessionError
from policy_api.access.token import RequestToken
from policy_api.http.context import AppContext


def get_context(request: Request) -> AppContext:
    context: AppContext = request.app.state.context
    return context


def get_identity(
    context: Annotated[AppContext, Depends(get_context)],
    authorization: Annotated[str | None, Header()] = None,
) -> Identity:
    """Resolve the caller from the bearer session token, or refuse."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing bearer session token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    session_token = authorization.split(" ", 1)[1].strip()
    try:
        return context.identity.authenticate(session_token)
    except UnknownSessionError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


def get_token(
    context: Annotated[AppContext, Depends(get_context)],
    identity: Annotated[Identity, Depends(get_identity)],
) -> RequestToken:
    """Mint the short-lived request token carrying the resolved entitlement (ADR-022)."""
    entitlement = context.entitlements.resolve(identity)
    return RequestToken.mint(entitlement)


def get_entitlement(token: Annotated[RequestToken, Depends(get_token)]) -> Entitlement:
    if token.is_expired():
        # Defensive: a token minted this request cannot normally be expired, but an entitlement
        # carried into a long-running stream can be — ADR-039's revalidation lane.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="entitlement expired")
    return token.entitlement


def require_feature(entitlement: Entitlement, feature: str) -> None:
    """Refuse a path the plan does not grant, before any work is done (ADR-022)."""
    if feature not in entitlement.features:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"plan {entitlement.plan_id!r} does not include {feature!r}",
        )


ContextDep = Annotated[AppContext, Depends(get_context)]
EntitlementDep = Annotated[Entitlement, Depends(get_entitlement)]

__all__ = [
    "ContextDep",
    "EntitlementDep",
    "get_context",
    "get_entitlement",
    "get_identity",
    "get_token",
    "require_feature",
]
