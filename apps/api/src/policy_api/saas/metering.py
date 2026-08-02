"""Usage metering — idempotent events keyed on the *acting* tenant (ADR-023/038).

Every metered AI operation emits one ``UsageEvent``. Two properties are load-bearing and
are exactly what M8's required tests assert:

* **Idempotency.** A retried request, a redelivered queue message, or a double-clicked
  export must not bill twice. Each event carries a caller-supplied ``idempotency_key``;
  the meter records the first arrival and silently ignores duplicates. This is why the
  managed platform (Stripe/Metronome) can be an at-least-once ``MeterSink`` seam without
  corrupting the bill.
* **Attribution correctness (ADR-038).** The event keys on ``billing_tenant_id`` — the
  tenant whose entitlement context authorised the inference — and *never* on the
  document's ``tenant_scope``. It additionally records ``tenant_scope_accessed`` for
  auditability (what content was touched), but that field is never an attribution key.
  The overwhelmingly common operation, "tenant B asks an AI question over the shared
  corpus", must bill tenant B, not the sentinel ``shared``.

The meter here is an in-memory system of record for CI and dev; forwarding events to the
managed billing platform is the ``MeterSink`` seam.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from policy_schema.models import TenantScope

from policy_api.access.entitlements import Entitlement

# Metered operation kinds. Extensible; these are the MVP AI/usage surfaces (ADR-023).
Operation = str
OP_AI_ANSWER: Operation = "ai_answer"
OP_SUMMARY: Operation = "summary"
OP_EXTRACTION: Operation = "extraction"
OP_SEARCH: Operation = "search"


@dataclass(frozen=True, slots=True)
class UsageEvent:
    """One metered operation. Attribution is ``billing_tenant_id``, never ``tenant_scope``.

    ``tenant_scope_accessed`` records *what content the operation touched* (``shared`` or a
    concrete tenant id) purely so an auditor can answer "what did this billed operation
    read"; it is deliberately not the billing key (ADR-038).
    """

    idempotency_key: str
    billing_tenant_id: str
    operation: Operation
    quantity: int  # units of the operation (e.g. answers, extractions)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    cache_hit: bool = False
    tenant_scope_accessed: TenantScope = "shared"
    timestamp: float = 0.0

    @classmethod
    def for_operation(
        cls,
        entitlement: Entitlement,
        *,
        idempotency_key: str,
        operation: Operation,
        quantity: int = 1,
        input_tokens: int = 0,
        output_tokens: int = 0,
        model: str = "",
        cache_hit: bool = False,
        tenant_scope_accessed: TenantScope = "shared",
        now: float | None = None,
    ) -> UsageEvent:
        """Build an event whose attribution comes from the resolved entitlement (ADR-038).

        The acting tenant is read from the entitlement's ``billing_tenant_id`` — the single
        authority's answer to "whose budget did this inference consume" — so no caller can
        accidentally attribute by document scope.
        """
        return cls(
            idempotency_key=idempotency_key,
            billing_tenant_id=entitlement.billing_tenant_id,
            operation=operation,
            quantity=quantity,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=model,
            cache_hit=cache_hit,
            tenant_scope_accessed=tenant_scope_accessed,
            timestamp=time.time() if now is None else now,
        )


@runtime_checkable
class MeterSink(Protocol):
    """Forwards accepted events to the managed billing platform (Stripe/Metronome seam).

    Called exactly once per *accepted* (non-duplicate) event, so an at-least-once sink is
    safe: the meter has already de-duplicated before the sink is invoked.
    """

    def emit(self, event: UsageEvent) -> None: ...


class UsageMeter:
    """The idempotent usage-event system of record (ADR-023/038).

    Records the first arrival of each ``idempotency_key`` and ignores every later one, so
    retries never double-bill. Aggregation is by ``billing_tenant_id`` — the attribution
    key — feeding the ADR-032/033 per-tenant cost dashboards.
    """

    def __init__(self, sink: MeterSink | None = None) -> None:
        self._events: dict[str, UsageEvent] = {}  # idempotency_key -> event
        self._sink = sink

    def record(self, event: UsageEvent) -> bool:
        """Record an event; return True if newly accepted, False if a duplicate was dropped."""
        if event.idempotency_key in self._events:
            return False
        self._events[event.idempotency_key] = event
        if self._sink is not None:
            self._sink.emit(event)
        return True

    def events(self) -> list[UsageEvent]:
        return list(self._events.values())

    def events_for(self, billing_tenant_id: str) -> list[UsageEvent]:
        """Every accepted event attributed to one acting tenant (ADR-038)."""
        return [e for e in self._events.values() if e.billing_tenant_id == billing_tenant_id]

    def usage_by_tenant(self) -> Mapping[str, int]:
        """Total metered quantity per acting tenant — the attribution roll-up."""
        totals: dict[str, int] = {}
        for e in self._events.values():
            totals[e.billing_tenant_id] = totals.get(e.billing_tenant_id, 0) + e.quantity
        return totals

    def __len__(self) -> int:
        return len(self._events)


@dataclass(slots=True)
class RecordingSink:
    """A ``MeterSink`` that keeps what it was handed — the test double for the managed seam."""

    emitted: list[UsageEvent] = field(default_factory=list)

    def emit(self, event: UsageEvent) -> None:
        self.emitted.append(event)


def total_tokens(events: Iterable[UsageEvent]) -> tuple[int, int]:
    """Sum (input, output) tokens across events — a small helper for cost roll-ups."""
    ins = outs = 0
    for e in events:
        ins += e.input_tokens
        outs += e.output_tokens
    return ins, outs


__all__ = [
    "OP_AI_ANSWER",
    "OP_EXTRACTION",
    "OP_SEARCH",
    "OP_SUMMARY",
    "MeterSink",
    "Operation",
    "RecordingSink",
    "UsageEvent",
    "UsageMeter",
    "total_tokens",
]
