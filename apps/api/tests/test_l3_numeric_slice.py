"""The ADR-046 numeric eval slice: metric is EXACT match on value + unit + period, not nDCG.

Accuracy here is binary and near-misses are the failure being guarded against — a plausible,
well-cited, wrong number copied into a spreadsheet. The slice references source spans by anchor
(ADR-040 discipline), pairs each with the datum a correct extraction must produce, and asserts L3
accepts every exact match and rejects every near-miss (wrong digit / unit / period / scale).
"""

from __future__ import annotations

import pytest
from policy_api.generation.verify import l3_reconcile
from policy_schema.models import CitedDatum

pytestmark = pytest.mark.g3

# (source span text, the exactly-correct datum) — the ground truth of the numeric slice.
_SLICE: list[tuple[str, CitedDatum]] = [
    (
        "The fiscal deficit rose to 5.2 percent of GDP in 2023.",
        CitedDatum("5.2", "a", unit="percent", period="2023"),
    ),
    (
        "Total health spending was 1,240 million rupees in FY2022.",
        CitedDatum("1240", "b", unit="million", period="FY2022"),
    ),
    ("Emissions fell by -3.4 percent year on year.", CitedDatum("-3.4", "c", unit="percent")),
]


@pytest.mark.parametrize(("source", "datum"), _SLICE)
def test_exact_match_reconciles(source: str, datum: CitedDatum) -> None:
    assert l3_reconcile(datum, source)


def test_near_misses_all_fail() -> None:
    source, correct = _SLICE[0]  # "5.2 percent of GDP in 2023"
    near_misses = [
        CitedDatum("5.3", "a", unit="percent", period="2023"),  # wrong digit
        CitedDatum("52", "a", unit="percent", period="2023"),  # wrong scale
        CitedDatum("5.2", "a", unit="percentage points", period="2023"),  # wrong unit
        CitedDatum("5.2", "a", unit="percent", period="2022"),  # wrong period
    ]
    assert not any(l3_reconcile(m, source) for m in near_misses)


def test_slice_exact_match_accuracy_is_measured() -> None:
    # The metric: fraction of the slice reconciling exactly. Correct extractions score 1.0.
    correct = sum(1 for source, datum in _SLICE if l3_reconcile(datum, source))
    assert correct / len(_SLICE) == pytest.approx(1.0)
