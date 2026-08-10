"""What the API is serving over — assembled once at startup, injected into every request.

The transport owns no policy. Every decision it needs already has an authority: entitlements come
from :class:`~policy_api.access.entitlements.EntitlementsService`, model arms from
:func:`~policy_api.generation.arms.resolve_arms`, quota from the M8 enforcer. This container just
holds those authorities so a route never constructs one — a route that built its own entitlements
service would be a second place access is computed, which is precisely what ADR-022 forbids.

It is also the seam the deployment target plugs into: the in-memory stores here become Postgres +
pgvector without a route changing, because routes only ever see the Protocol types.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from policy_schema.interfaces import (
    EmbeddingModel,
    FilteredVectorStore,
    LexicalStore,
    MetadataStore,
)

from policy_api.access.entitlements import ControlFields, EntitlementsService
from policy_api.access.identity import IdentityProvider
from policy_api.generation.arms import ModelArms, resolve_arms
from policy_api.generation.boundary import RightsSource
from policy_api.generation.cache import AnswerCache
from policy_api.saas.metering import UsageMeter
from policy_api.saas.quota import QuotaEnforcer


@dataclass(slots=True)
class AppContext:
    """Everything a request handler may reach for. Constructed once, never per-request."""

    identity: IdentityProvider
    entitlements: EntitlementsService
    embedder: EmbeddingModel
    vectors: FilteredVectorStore
    lexical: LexicalStore
    metadata: MetadataStore
    control_fields_by_id: Mapping[str, ControlFields]
    arms: ModelArms = field(default_factory=resolve_arms)
    meter: UsageMeter = field(default_factory=UsageMeter)
    quota: QuotaEnforcer = field(default_factory=QuotaEnforcer)
    cache: AnswerCache | None = None
    sor: RightsSource | None = None
    index_version: int = 1
    parse_version: int = 1


__all__ = ["AppContext"]
