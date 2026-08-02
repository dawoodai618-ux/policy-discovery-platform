"""Alerts — saved-search alerts (F7) and operational alerts, one small emitter (ADR-023/033).

Two alert sources share one sink so the tenant-admin surface and the ops surface use the
same primitive:

* **Saved-search alerts (F7).** A tenant saves a query; when new corpus content matches it,
  an alert fires. Matching reuses the entitlement *profile* so an alert never surfaces a
  document the saver could not see — a saved search is not a rights bypass.
* **Operational alerts (ADR-033).** A quota breach, or a rights-propagation lane exceeding
  its SLO (ADR-039), raises an alert on the same channel.

Delivery (email/webhook) is the seam; ``AlertSink`` is where a real notifier plugs in.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from policy_schema.models import Document

from policy_api.access.entitlements import ControlFields, Entitlement

AlertKind = Literal["saved_search", "quota", "sla"]


@dataclass(frozen=True, slots=True)
class Alert:
    """One fired alert. ``subject_ids`` are the documents/keys that triggered it."""

    kind: AlertKind
    tenant_id: str
    message: str
    subject_ids: tuple[str, ...] = ()


@runtime_checkable
class AlertSink(Protocol):
    """Delivers alerts (email/webhook). The managed notifier is the seam."""

    def deliver(self, alert: Alert) -> None: ...


@dataclass(slots=True)
class RecordingAlertSink:
    """Keeps delivered alerts — the test double and the in-memory dev sink."""

    delivered: list[Alert] = field(default_factory=list)

    def deliver(self, alert: Alert) -> None:
        self.delivered.append(alert)


@dataclass(frozen=True, slots=True)
class SavedSearch:
    """A stored query owned by one tenant (F7). Matching is intentionally simple here —
    the retrieval stack (M5) is the real matcher; this fires the *alert* over its output."""

    search_id: str
    tenant_id: str
    query_terms: frozenset[str]

    def matches(self, document: Document) -> bool:
        """True if every saved term appears in the document title (a deterministic stand-in)."""
        haystack = document.title.lower()
        return all(term.lower() in haystack for term in self.query_terms)


class AlertEngine:
    """Evaluates saved searches against new content and raises operational alerts (ADR-023/033)."""

    def __init__(self, sink: AlertSink | None = None) -> None:
        self._sink = sink or RecordingAlertSink()
        self._searches: dict[str, SavedSearch] = {}

    @property
    def sink(self) -> AlertSink:
        return self._sink

    def save_search(self, search: SavedSearch) -> None:
        self._searches[search.search_id] = search

    def _fire(self, alert: Alert) -> Alert:
        self._sink.deliver(alert)
        return alert

    def evaluate_new_documents(
        self, new_documents: Sequence[Document], *, entitlement: Entitlement
    ) -> list[Alert]:
        """Fire a saved-search alert for each of this tenant's searches a new doc matches.

        The entitlement's ``search`` profile gates matching, so a saved search can only
        alert on documents its owner is actually entitled to see (F6/ADR-038) — a saved
        query is never a way around the access rule.
        """
        profile = entitlement.profile("search")
        tenant = entitlement.billing_tenant_id
        alerts: list[Alert] = []
        for search in self._searches.values():
            if search.tenant_id != tenant:
                continue
            hits = tuple(
                d.id
                for d in new_documents
                if profile.permits(
                    ControlFields(tenant_scope=d.tenant_scope, visibility=d.visibility)
                )
                and search.matches(d)
            )
            if hits:
                alerts.append(
                    self._fire(
                        Alert(
                            kind="saved_search",
                            tenant_id=tenant,
                            message=f"{len(hits)} new document(s) match search {search.search_id}",
                            subject_ids=hits,
                        )
                    )
                )
        return alerts

    def raise_quota_alert(self, tenant_id: str, meter_name: str) -> Alert:
        return self._fire(
            Alert(kind="quota", tenant_id=tenant_id, message=f"quota exceeded: {meter_name}")
        )

    def raise_sla_alert(self, tenant_id: str, detail: str) -> Alert:
        return self._fire(Alert(kind="sla", tenant_id=tenant_id, message=detail))


def all_subject_ids(alerts: Iterable[Alert]) -> set[str]:
    ids: set[str] = set()
    for a in alerts:
        ids.update(a.subject_ids)
    return ids


__all__ = [
    "Alert",
    "AlertEngine",
    "AlertKind",
    "AlertSink",
    "RecordingAlertSink",
    "SavedSearch",
    "all_subject_ids",
]
