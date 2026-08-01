"""The gate harness (ADR-031): turn the four separately-declared release gates into one
enforcement spine with **no manual override** for isolation and eval.

:func:`enforce` raises :class:`GateBlocked` the moment any result blocks — there is
deliberately no ``force`` argument, because "a gate that can be waived is a hope"
(ADR-031). The concrete checks are pure functions over plain data so this module depends
only on ``policy_schema``:

* :func:`isolation_gate` — **G1**: no returned unit carries a disallowed ``tenant_scope``.
* :func:`entitlement_gate` — **G2**: the ``(identity × plan) ∩ rights`` intersection matches
  expectation on each case (the caller supplies actual-vs-expected from the real
  Entitlements service — see ``apps/api/tests/test_gate_harness.py``).
* :func:`eval_gate` / :func:`should_cutover` — **G3**: a candidate metric must beat the
  baseline before it ships; this is exactly the ADR-011 blue/green eval-gated cutover.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from policy_schema.models import Passage

GateStatus = Literal["pass", "block", "skip"]


@dataclass(frozen=True, slots=True)
class GateResult:
    """The outcome of one gate. ``skip`` means the gate could not run (e.g. no DB), which
    is distinct from ``pass`` and is never treated as a pass by :func:`enforce`."""

    name: str
    status: GateStatus
    detail: str = ""
    violations: tuple[str, ...] = field(default_factory=tuple)

    @property
    def blocks(self) -> bool:
        return self.status == "block"


class GateBlocked(Exception):
    """Raised by :func:`enforce` when one or more gates block — this stops the pipeline."""

    def __init__(self, blocking: Sequence[GateResult]) -> None:
        self.blocking = tuple(blocking)
        names = ", ".join(f"{r.name} ({len(r.violations)} violation(s))" for r in blocking)
        super().__init__(f"release blocked by gate(s): {names}")


def enforce(results: Iterable[GateResult]) -> None:
    """Block if any result blocks. No override — this is the ADR-031 guarantee in code."""
    blocking = [r for r in results if r.blocks]
    if blocking:
        raise GateBlocked(blocking)


def isolation_gate(
    name: str, returned: Sequence[Passage], allowed_scopes: Iterable[str]
) -> GateResult:
    """G1 — every returned passage must sit in an allowed tenant scope, else block."""
    allowed = set(allowed_scopes)
    leaked = [p.id for p in returned if p.tenant_scope not in allowed]
    if leaked:
        return GateResult(name, "block", "foreign tenant_scope returned", tuple(leaked))
    return GateResult(name, "pass", f"{len(returned)} unit(s) all in scope")


def entitlement_gate(name: str, cases: Sequence[tuple[str, bool, bool]]) -> GateResult:
    """G2 — cases are ``(label, actual_permit, expected_permit)``; any mismatch blocks."""
    mismatched = [
        f"{label}: permit={actual} expected={expected}"
        for label, actual, expected in cases
        if actual != expected
    ]
    if mismatched:
        return GateResult(name, "block", "entitlement intersection wrong", tuple(mismatched))
    return GateResult(name, "pass", f"{len(cases)} case(s) correct")


def eval_gate(
    name: str,
    candidate: float,
    baseline: float,
    *,
    higher_is_better: bool = True,
    min_delta: float = 0.0,
) -> GateResult:
    """G3 — a candidate ships only if it beats the baseline by at least ``min_delta``."""
    delta = candidate - baseline if higher_is_better else baseline - candidate
    if delta >= min_delta:
        return GateResult(name, "pass", f"candidate={candidate:.4f} baseline={baseline:.4f}")
    return GateResult(
        name,
        "block",
        f"candidate={candidate:.4f} does not beat baseline={baseline:.4f}",
        (f"delta={delta:.4f} < min_delta={min_delta:.4f}",),
    )


def should_cutover(
    candidate: float,
    baseline: float,
    *,
    higher_is_better: bool = True,
    min_delta: float = 0.0,
) -> bool:
    """Blue/green cutover decision (ADR-011): cut over iff the eval gate passes."""
    return (
        eval_gate(
            "cutover",
            candidate,
            baseline,
            higher_is_better=higher_is_better,
            min_delta=min_delta,
        ).status
        == "pass"
    )


__all__ = [
    "GateBlocked",
    "GateResult",
    "GateStatus",
    "enforce",
    "entitlement_gate",
    "eval_gate",
    "isolation_gate",
    "should_cutover",
]
