"""Map-reduce structural citation propagation (ADR-035) and query-complexity routing (ADR-016)."""

from __future__ import annotations

from collections.abc import Sequence

from policy_api.generation.routing import classify
from policy_api.generation.summarize import Section, map_reduce_summary
from policy_api.generation.testing import ConstantJudge
from policy_schema.models import Claim

# Isolate the ADR-035 structural-propagation rule (L1 over the carried set) from L2 scoring.
_PASS = ConstantJudge(1.0)


class _CitingGenerator:
    """A generator whose citations are scripted, so we can test what the reduce step may re-emit."""

    name = "citing"
    version = "1"

    def __init__(self, map_anchor: str, reduce_anchors: Sequence[str]) -> None:
        self._map_anchor = map_anchor
        self._reduce_anchors = list(reduce_anchors)
        self._map_done = False

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        if not self._map_done and self._map_anchor in allowed_anchor_ids:
            self._map_done = True
            return [Claim(text="Section summary.", citation_anchor_ids=[self._map_anchor])]
        # reduce step: try to emit the scripted anchors (some may be un-carried / minted)
        return [Claim(text="Document summary.", citation_anchor_ids=list(self._reduce_anchors))]


_CLOSURE = {"c1": "Section one text.", "c2": "Section two text."}
_SECTIONS = [Section("s1", "[c1] Section one text.", ("c1",))]


def test_reduce_may_only_re_emit_carried_anchors() -> None:
    # Map carries c1; a reduce step that tries to mint c2 (never grounded) is rejected by L1.
    gen = _CitingGenerator(map_anchor="c1", reduce_anchors=["c2"])
    answer = map_reduce_summary(
        _SECTIONS, generator=gen, closure_text_by_anchor=_CLOSURE, judge=_PASS
    )
    assert answer.abstained  # the minted-anchor claim never ships


def test_reduce_re_emitting_a_carried_anchor_survives() -> None:
    gen = _CitingGenerator(map_anchor="c1", reduce_anchors=["c1"])
    answer = map_reduce_summary(
        _SECTIONS, generator=gen, closure_text_by_anchor=_CLOSURE, judge=_PASS
    )
    assert not answer.abstained
    assert answer.claims[0].citation_anchor_ids == ["c1"]


def test_router_is_single_pass_at_mvp() -> None:
    assert classify("what is the fiscal deficit").route == "single_pass"
    decision = classify("compare the deficit across 2022 and 2023")
    assert decision.route == "single_pass"  # agentic is post-MVP (B5)
    assert decision.looks_multipart  # but the complexity signal is recorded
