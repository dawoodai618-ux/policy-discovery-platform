"""L1 — deterministic anchor-validity, and regenerate-once-or-abstain (ADR-015/035).

This is the atomic grounding guarantee of the whole platform, and it is *deterministic*:
a claim survives only if it cites at least one anchor and **every** anchor it cites lies
inside the supplied-context closure. L2 entailment and L3 numeric reconciliation are M7 —
they are not skipped to cut corners, they are simply out of M1 scope (ADR-052). If no claim
survives L1, the system abstains rather than emitting an unsupported answer.
"""

from __future__ import annotations

from collections.abc import Sequence

from policy_schema.models import Answer, Claim


def l1_valid(claim: Claim, allowed_anchor_ids: Sequence[str]) -> bool:
    """A claim passes L1 iff it cites >=1 anchor, all within the closure."""
    if not claim.citation_anchor_ids:
        return False
    allowed = set(allowed_anchor_ids)
    return all(anchor_id in allowed for anchor_id in claim.citation_anchor_ids)


def verify(claims: Sequence[Claim], allowed_anchor_ids: Sequence[str]) -> Answer:
    """Keep only L1-valid claims; abstain if none survive."""
    kept = [c for c in claims if l1_valid(c, allowed_anchor_ids)]
    if not kept:
        return Answer.abstain()
    return Answer(abstained=False, claims=kept, reason=None)
