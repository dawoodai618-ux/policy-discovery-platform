"""Per-operation unit economics and the reconciliation rule (ADR-032/033/038).

The Chain D promise: we can see what each tenant costs, the metered price sits *above* that
cost, and the levers that control spend never touch the correctness floor. This module
supplies the two halves M8 must demonstrate:

* **Routed per-answer cost.** Token counts × the model's published rate. Model routing
  (Opus for answers that need it, Haiku for volume) and cache hits are cost *levers*
  (ADR-032) — a cache hit costs a small read fee, not a full generation — so the cost of an
  operation depends on how it was routed, which is precisely what the meter records.
* **Reconciliation.** ``reconcile`` asserts the metered price clears the routed cost with a
  required margin. Prices themselves are unset (#7/#13) — this is the *machinery* that makes
  a price sheet checkable, and the ``margin`` is expressed as a multiple so it stays
  price-agnostic.

Per-tenant aggregation keys on ``billing_tenant_id`` (ADR-038), so a heavy-AI tenant shows
up on its own dashboard line and is never folded into shared-corpus overhead.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from policy_api.saas.metering import UsageEvent

# Published per-MTok rates (USD), input/output, from CLAUDE.md's model table. Version-
# stamped by model id so a price change is a data edit, not a code change (ADR-019/032).
_PER_MTOK = 1_000_000.0


@dataclass(frozen=True, slots=True)
class ModelRate:
    """Input/output price per token for one model, plus its cache-read discount (ADR-032)."""

    model: str
    input_per_mtok: float
    output_per_mtok: float
    cache_read_multiplier: float = 0.1  # prompt-cache reads bill at a fraction of input

    def cost(self, *, input_tokens: int, output_tokens: int, cache_hit: bool = False) -> float:
        in_rate = self.input_per_mtok / _PER_MTOK
        out_rate = self.output_per_mtok / _PER_MTOK
        if cache_hit:
            in_rate *= self.cache_read_multiplier
        return input_tokens * in_rate + output_tokens * out_rate


# Lead + volume tiers (CLAUDE.md). Residency/self-host models add rows without new code.
OPUS = ModelRate(model="claude-opus-4-8", input_per_mtok=5.0, output_per_mtok=25.0)
HAIKU = ModelRate(model="claude-haiku-4-5", input_per_mtok=1.0, output_per_mtok=5.0)


class CostModel:
    """Turns metered token usage into a routed dollar cost (ADR-032)."""

    def __init__(self, rates: Iterable[ModelRate] = (OPUS, HAIKU)) -> None:
        self._rates = {r.model: r for r in rates}

    def rate_for(self, model: str) -> ModelRate:
        try:
            return self._rates[model]
        except KeyError as exc:  # an un-priced model is a config error, not a silent $0
            raise KeyError(f"no rate configured for model {model!r}") from exc

    def event_cost(self, event: UsageEvent) -> float:
        """Routed cost of one metered operation, honouring model routing and cache hits."""
        rate = self.rate_for(event.model)
        return rate.cost(
            input_tokens=event.input_tokens,
            output_tokens=event.output_tokens,
            cache_hit=event.cache_hit,
        )

    def total_cost(self, events: Iterable[UsageEvent]) -> float:
        return sum(self.event_cost(e) for e in events)

    def cost_by_tenant(self, events: Iterable[UsageEvent]) -> Mapping[str, float]:
        """Routed cost per acting tenant — the ADR-033 per-tenant dashboard roll-up."""
        totals: dict[str, float] = {}
        for e in events:
            totals[e.billing_tenant_id] = totals.get(e.billing_tenant_id, 0.0) + self.event_cost(e)
        return totals


@dataclass(frozen=True, slots=True)
class Reconciliation:
    """The verdict of checking a metered price against routed cost (ADR-032)."""

    billing_tenant_id: str
    routed_cost: float
    metered_price: float
    required_margin: float  # price must be >= cost * required_margin

    @property
    def margin_floor(self) -> float:
        return self.routed_cost * self.required_margin

    @property
    def reconciles(self) -> bool:
        """True iff the price provably clears cost with the required margin (ADR-032)."""
        return self.metered_price >= self.margin_floor

    @property
    def gross_margin(self) -> float:
        """Realised gross margin fraction; 1.0 means price == cost (no margin)."""
        if self.metered_price == 0.0:
            return 0.0
        return (self.metered_price - self.routed_cost) / self.metered_price


def reconcile(
    *,
    billing_tenant_id: str,
    routed_cost: float,
    metered_price: float,
    required_margin: float = 2.0,
) -> Reconciliation:
    """ADR-032's rule as a checkable function: metered price must exceed routed cost × margin.

    ``required_margin`` defaults to 2× (the cost model's stated 2-3× markup floor), and is a
    multiple rather than a price so the check stays valid whatever the eventual price sheet.
    """
    return Reconciliation(
        billing_tenant_id=billing_tenant_id,
        routed_cost=routed_cost,
        metered_price=metered_price,
        required_margin=required_margin,
    )


__all__ = [
    "HAIKU",
    "OPUS",
    "CostModel",
    "ModelRate",
    "Reconciliation",
    "reconcile",
]
