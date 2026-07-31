"""L1 deterministic anchor-validity + abstention (ADR-015/035) — the gate's atomic guarantee.

These are the core M1 guarantees and they are deterministic, so they run everywhere with no
DB or LLM (IMPLEMENTATION_PLAN M1: "L1 is deterministic, so M1 is not blocked on the panel").
"""

from __future__ import annotations

from policy_api.slice.verify import l1_valid, verify
from policy_schema.models import Claim

# The supplied-context closure's allowed anchor ids for these unit tests.
ALLOWED = ["man:v1:p1:0-40", "man:v1:p2:0-55"]


def test_l1_rejects_a_fabricated_out_of_closure_anchor() -> None:
    fabricated = Claim(text="The deficit fell to 2%.", citation_anchor_ids=["man:v1:p9:999-1000"])
    assert not l1_valid(fabricated, ALLOWED)
    assert verify([fabricated], ALLOWED).abstained


def test_l1_rejects_a_claim_with_no_citation() -> None:
    uncited = Claim(text="Trust me.", citation_anchor_ids=[])
    assert not l1_valid(uncited, ALLOWED)


def test_l1_rejects_partial_fabrication() -> None:
    # One real anchor + one fabricated → the whole claim fails (every citation must resolve).
    mixed = Claim(text="x", citation_anchor_ids=[ALLOWED[0], "man:v1:p9:1-2"])
    assert not l1_valid(mixed, ALLOWED)


def test_l1_keeps_a_fully_grounded_claim() -> None:
    grounded = Claim(text="Renewables reach 60%.", citation_anchor_ids=[ALLOWED[1]])
    answer = verify([grounded], ALLOWED)
    assert not answer.abstained
    assert answer.claims == [grounded]


def test_abstains_when_no_claim_survives() -> None:
    answer = verify([], ALLOWED)
    assert answer.abstained
    assert answer.reason is not None
