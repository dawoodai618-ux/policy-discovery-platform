"""The SoR re-check drops revoked passages and abstains if that empties the set (ADR-039).

The denormalised control fields on a Passage can be stale; the authoritative store is re-checked
immediately before context enters a prompt — the lowest-volume, highest-consequence point. A passage
whose *current* rights no longer permit the ``ai_generate`` path is dropped even though its indexed
copy still says otherwise, and if the evidence set empties the caller abstains.
"""

from __future__ import annotations

import pytest
from policy_api.access.entitlements import ControlFields
from policy_api.generation.boundary import DictRightsSource, sor_recheck
from policy_api.retrieval.testing import entitlement_for
from policy_schema.models import Anchor, Passage

pytestmark = (
    pytest.mark.g1
)  # rights-revocation is a cross-tenant/rights isolation case (ADR-039/031)


def _passage(pid: str, manifestation_id: str) -> Passage:
    return Passage(
        id=pid,
        manifestation_id=manifestation_id,
        parse_version=1,
        kind="paragraph",
        text="A policy finding.",
        anchor=Anchor(manifestation_id, 1, 1, 0, 16, pid),
    )


_PROFILE = entitlement_for(ai=True).profile("ai_generate")
_CLOSURE = [_passage("p1", "m1"), _passage("p2", "m2")]
_CURRENT = {
    "m1": ControlFields(),  # shared / full_text / may_generate_ai_derivative=True
    "m2": ControlFields(),
}


def test_all_permitted_survive() -> None:
    result = sor_recheck(_CLOSURE, DictRightsSource(_CURRENT), _PROFILE)
    assert not result.abstained
    assert {p.id for p in result.surviving} == {"p1", "p2"}


def test_revoked_manifestation_is_dropped() -> None:
    sor = DictRightsSource(_CURRENT)
    sor.revoke("m2")  # licence lapsed — the authority no longer knows this document
    result = sor_recheck(_CLOSURE, sor, _PROFILE)
    assert result.dropped_ids == ["p2"]
    assert {p.id for p in result.surviving} == {"p1"}


def test_ai_derivative_flip_is_dropped_despite_stale_index() -> None:
    sor = DictRightsSource(_CURRENT)
    # may_generate_ai_derivative flipped false in the SoR; the denormalised Passage still says true.
    sor.set_fields("m1", ControlFields(may_generate_ai_derivative=False))
    result = sor_recheck(_CLOSURE, sor, _PROFILE)
    assert result.dropped_ids == ["p1"]  # SoR authority beats the stale index


def test_emptying_the_evidence_set_signals_abstention() -> None:
    sor = DictRightsSource(_CURRENT)
    sor.revoke("m1")
    sor.revoke("m2")
    result = sor_recheck(_CLOSURE, sor, _PROFILE)
    assert result.abstained and not result.surviving
