"""The answer cache, brought inside the ADR-012 rule it was silently exempt from (ADR-048).

A cache is a retrieval store like any other, so the controlling access decision must travel *into
the key*, not be checked around it. Three rules make it safe:

* **(a) Keying.** ``hash(normalised_query, billing_tenant_id, resolved_predicate_profile,
  index_version, parse_version, generation_model_version)``. Never the query alone (leaks across
  tenants), and never ``tenant_id`` alone (leaks *within* a tenant across plans — two users on
  different plans have different entitlements, which is exactly what the *profile* expresses).
* **(b) No cross-tenant semantic matching.** There is deliberately no similarity/near-miss lookup —
  approximate matching is the mechanism that defeats key-based isolation (OWASP LLM08). Lookup is
  exact-key only.
* **(c) Revocation-aware.** Each entry records the manifestations it was generated from, so the
  ADR-039 revocation lane reaches the *answers* already computed from a passage, not only the
  indexes that contain it.

In-memory here; Redis is the seam. The store never returns an entry across a key boundary, so the
cross-tenant and cross-plan leak cases reduce to "the key differs" — which the tests assert.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field

from policy_schema.models import Answer

from policy_api.access.entitlements import PredicateProfile


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _profile_fingerprint(profile: PredicateProfile) -> str:
    """A stable digest of everything a profile uses to permit — so two plans key differently."""
    parts = (
        profile.path,
        "|".join(sorted(profile.allowed_tenant_scopes)),
        profile.granted_visibility,
        profile.required_visibility,
        str(profile.require_ai_derivative),
        str(profile.require_redistribution),
        str(profile.available),
    )
    return _sha256("\x1f".join(parts))


def answer_cache_key(
    *,
    query: str,
    billing_tenant_id: str,
    profile: PredicateProfile,
    index_version: int,
    parse_version: int,
    generation_model_version: str,
) -> str:
    """The ADR-048 cache key. The resolved profile is key material, not a check around the key."""
    normalised_query = " ".join(query.lower().split())
    material = "\x1f".join(
        (
            normalised_query,
            billing_tenant_id,
            _profile_fingerprint(profile),
            str(index_version),
            str(parse_version),
            generation_model_version,
        )
    )
    return _sha256(material)


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """A cached answer plus the manifestations it depends on (for ADR-039 revocation)."""

    answer: Answer
    manifestation_ids: frozenset[str] = field(default_factory=frozenset)


class AnswerCache:
    """Exact-key answer cache with anchor-tracked (manifestation-tracked) revocation.

    There is intentionally no semantic-similarity lookup: ADR-048(b) forbids approximate matching
    across a tenant boundary, and the simplest way to guarantee that is to not build the mechanism.
    """

    def __init__(self) -> None:
        self._entries: dict[str, CacheEntry] = {}
        # manifestation_id -> the keys whose answers were derived from it (revocation index).
        self._by_manifestation: dict[str, set[str]] = {}

    def get(self, key: str) -> Answer | None:
        entry = self._entries.get(key)
        return entry.answer if entry is not None else None

    def put(self, key: str, answer: Answer, *, manifestation_ids: Iterable[str]) -> None:
        mids = frozenset(manifestation_ids)
        self._entries[key] = CacheEntry(answer=answer, manifestation_ids=mids)
        for mid in mids:
            self._by_manifestation.setdefault(mid, set()).add(key)

    def invalidate_manifestation(self, manifestation_id: str) -> int:
        """Drop every cached answer derived from a manifestation — the ADR-039 revocation reach."""
        keys = self._by_manifestation.pop(manifestation_id, set())
        for key in keys:
            entry = self._entries.pop(key, None)
            if entry is None:
                continue
            # Detach this key from any *other* manifestations it also depended on.
            for other in entry.manifestation_ids:
                remaining = self._by_manifestation.get(other)
                if remaining is not None:
                    remaining.discard(key)
                    if not remaining:
                        self._by_manifestation.pop(other, None)
        return len(keys)

    def __len__(self) -> int:
        return len(self._entries)


__all__ = ["AnswerCache", "CacheEntry", "answer_cache_key"]
