"""Gate-harness tests: the eval gate blocks a regression, and ``enforce`` has no override.

Marked ``g3`` (the eval gate) — the G1/G2 wiring is meta-tested against the real access
primitives in ``apps/api/tests/test_gate_harness.py``.
"""

from __future__ import annotations

import pytest
from policy_eval.gate import (
    GateBlocked,
    GateResult,
    enforce,
    eval_gate,
    should_cutover,
)

pytestmark = pytest.mark.g3


def test_eval_gate_passes_when_candidate_beats_baseline() -> None:
    result = eval_gate("tier1", candidate=0.81, baseline=0.80)
    assert result.status == "pass"
    assert not result.blocks


def test_eval_gate_blocks_a_regression() -> None:
    result = eval_gate("tier1", candidate=0.79, baseline=0.80)
    assert result.status == "block"
    assert result.blocks


def test_min_delta_requires_a_real_improvement() -> None:
    # A dead-heat does not clear a required margin.
    assert eval_gate("t", 0.80, 0.80, min_delta=0.01).blocks


def test_should_cutover_matches_the_gate() -> None:
    assert should_cutover(0.90, 0.80) is True
    assert should_cutover(0.70, 0.80) is False


def test_enforce_raises_on_any_block_and_lists_it() -> None:
    results = [
        GateResult("g-ok", "pass"),
        GateResult("g-skip", "skip"),
        GateResult("g-bad", "block", "boom", ("v1", "v2")),
    ]
    with pytest.raises(GateBlocked) as excinfo:
        enforce(results)
    assert [r.name for r in excinfo.value.blocking] == ["g-bad"]


def test_enforce_treats_skip_as_not_a_pass_but_does_not_block() -> None:
    # A skipped gate (e.g. no DB) must not silently satisfy the pipeline, but on its own it
    # is not a block either — only a real "block" stops the release.
    enforce([GateResult("g", "skip")])  # does not raise


def test_enforce_is_green_when_all_pass() -> None:
    enforce([GateResult("a", "pass"), GateResult("b", "pass")])  # does not raise
