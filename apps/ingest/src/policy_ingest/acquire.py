"""Acquisition adapters — the three ADR-003/044 channels (open · licensed · tenant-private).

Curated-deep first: **self-built adapters for open sources** are the core index; the
**licensed** channel is modelled in the schema but *unpopulated* (its adapter yields
nothing until a feed is configured); the **tenant-private** channel is wired for F8's B4
GA. An adapter's job ends at handing raw bytes plus provenance to :mod:`validate`; it does
**not** assign canonical rights — that happens in the validate/rights-tag stage, before any
parse artifact exists (ADR-009 rights-before-exposure).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from policy_schema.models import SHARED, Channel, TenantScope, Visibility

from policy_ingest.artifacts import content_hash_bytes


@dataclass(frozen=True, slots=True)
class AcquiredDocument:
    """Raw bytes + provenance handed out by an adapter — *not yet rights-tagged*."""

    source_url: str
    channel: Channel
    raw: bytes
    declared_title: str
    # Provenance hints the adapter knows; the canonical Rights are computed in validate.
    tenant_scope: TenantScope = SHARED
    declared_license_id: str = "open-sample"
    declared_visibility: Visibility = "full_text"
    residency_bound: bool = False

    @property
    def content_hash(self) -> str:
        return content_hash_bytes(self.raw)


class SourceAdapter(Protocol):
    """A channel adapter yielding untrusted raw documents (ADR-044)."""

    channel: Channel

    def fetch(self) -> Iterator[AcquiredDocument]: ...


@dataclass(frozen=True, slots=True)
class OpenSourceItem:
    source_url: str
    raw: bytes
    title: str


class OpenSourceAdapter:
    """Self-built open-source adapter (ADR-044): fetches curated open/public documents.

    Kept transport-agnostic — the caller supplies already-fetched items (bytes + url +
    title), which is what a per-source HTTP/portal adapter produces. Everything acquired
    here is shared-corpus, open-licensed, full-text.
    """

    channel: Channel = "open"

    def __init__(self, items: list[OpenSourceItem]) -> None:
        self._items = items

    def fetch(self) -> Iterator[AcquiredDocument]:
        for item in self._items:
            yield AcquiredDocument(
                source_url=item.source_url,
                channel="open",
                raw=item.raw,
                declared_title=item.title,
                tenant_scope=SHARED,
                declared_license_id="open-sample",
                declared_visibility="full_text",
            )


class LicensedAdapter:
    """Licensed/partner channel — *modelled but unpopulated* (ADR-044, open #3).

    The channel exists in the schema from day one; wiring a real feed is ingestion
    configuration, not a migration. Until a feed is configured, it yields nothing.
    """

    channel: Channel = "licensed"

    def fetch(self) -> Iterator[AcquiredDocument]:
        return iter(())


class TenantPrivateAdapter:
    """Tenant-private upload channel (F8): tenant-scoped, residency-bound by default.

    Wired for B4 GA behind the M2 isolation guarantees. Content acquired here is scoped to
    one tenant and marked residency-bound, so the parse tier never escalates it off the
    local worker (ADR-041).
    """

    channel: Channel = "tenant_private"

    def __init__(self, tenant_id: str, uploads: list[OpenSourceItem]) -> None:
        self._tenant_id = tenant_id
        self._uploads = uploads

    def fetch(self) -> Iterator[AcquiredDocument]:
        for item in self._uploads:
            yield AcquiredDocument(
                source_url=item.source_url,
                channel="tenant_private",
                raw=item.raw,
                declared_title=item.title,
                tenant_scope=self._tenant_id,
                declared_license_id="tenant-private",
                declared_visibility="full_text",
                residency_bound=True,
            )
