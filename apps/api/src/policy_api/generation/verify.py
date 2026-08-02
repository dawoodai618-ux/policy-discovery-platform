"""The grounding gate: L1 (deterministic) + L2 (entailment) + L3 (numeric) — ADR-015/043/046.

Three complementary checks, none sufficient alone (Chain B):

* **L1** — deterministic anchor-validity: every cited anchor resolves inside the ADR-035
  supplied-context closure. Cheap, absolute, no model. Kills fabricated / out-of-context citations.
* **L2** — entailment/faithfulness: a *prose* claim must be entailed by the passages it cites,
  scored by a version-stamped :class:`EntailmentJudge`. The judge only scores; this layer owns the
  ADR-043 threshold and the borderline band that escalates a close call to an Opus adjudicator.
* **L3** — numeric reconciliation: a claim carrying a :class:`CitedDatum` has its value re-read from
  the cited source span and compared **exactly** — digits, sign, scale, and any stated unit / period
  / basis. L3 runs *in addition to* L1 and *substitutes for* L2 on bare data, because semantic
  entailment is systematically too permissive for numbers (5.2 vs 5.3, or "% GDP" vs "% revenue").

A claim is never emitted before it passes. On failure the caller regenerates once, then abstains
(ADR-015). The **confidence surfaced to the reader is the gate's own signal** — never a retrieval or
rerank score (ADR-047).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation

from policy_schema.interfaces import EntailmentJudge
from policy_schema.models import Answer, CitedDatum, Claim

from policy_api.retrieval.lexical import _tokenize

# Conservative launch posture (ADR-043): biased toward abstention for the internal-first B3
# launch, relaxed only against measured abstention-correctness data. Both are eval-tracked.
L2_THRESHOLD = 0.6
BORDERLINE_BAND = 0.1

# A number token: optional sign, digits with optional thousands separators, optional decimal.
_NUMBER_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


def l1_valid(claim: Claim, allowed_anchor_ids: Sequence[str]) -> bool:
    """L1: the claim cites >=1 anchor and every cited anchor is inside the closure."""
    if not claim.citation_anchor_ids:
        return False
    allowed = set(allowed_anchor_ids)
    return all(anchor_id in allowed for anchor_id in claim.citation_anchor_ids)


def _normalize_number(raw: str) -> Decimal | None:
    """Parse a source-written number to an exact Decimal (commas/%/currency stripped, sign kept)."""
    stripped = raw.strip().replace(",", "").rstrip("%").strip().lstrip("$£€").strip()
    if not stripped:
        return None
    try:
        return Decimal(stripped)
    except (InvalidOperation, ValueError):
        return None


def _source_numbers(text: str) -> set[Decimal]:
    """Every number token in a source span, normalised — the set L3 reconciles against."""
    out: set[Decimal] = set()
    for match in _NUMBER_RE.findall(text):
        value = _normalize_number(match)
        if value is not None:
            out.add(value)
    return out


def l3_reconcile(datum: CitedDatum, source_text: str) -> bool:
    """L3: re-read the value + stated qualifiers from the source and match them exactly (ADR-046).

    Deterministic and conservative — a mismatch fails closed, which is the correct bias for a
    number that will be copied into a spreadsheet. The value (normalised) must appear as a token in
    the source span, and any stated unit / period / basis must appear verbatim (case-insensitive):
    a value present but under a different unit, year or basis is exactly the factually-fatal,
    semantically-negligible failure L3 exists to catch.
    """
    target = _normalize_number(datum.value)
    if target is None or target not in _source_numbers(source_text):
        return False
    haystack = source_text.lower()
    for qualifier in (datum.unit, datum.period, datum.basis):
        if qualifier and qualifier.strip() and qualifier.strip().lower() not in haystack:
            return False
    return True


class LexicalEntailmentJudge:
    """Deterministic CI-default L2 judge: fraction of claim terms present in the cited passages.

    Not real NLI — but a *semantically meaningful* score (a claim about content absent from its
    citations scores low), so the gate wiring and threshold behaviour are exercised in CI without a
    provider call. The real Haiku judge (``policy_api.generation.claude_judge``) is the production
    default; both are version-stamped :class:`EntailmentJudge` swaps decided by the ADR-019 bakeoff.
    """

    name = "lexical-entailment"
    version = "1"

    def entails(self, claim_text: str, passages: Sequence[str]) -> float:
        claim_terms = set(_tokenize(claim_text))
        if not claim_terms:
            return 0.0
        passage_terms = set(_tokenize(" ".join(passages)))
        return len(claim_terms & passage_terms) / len(claim_terms)


@dataclass(frozen=True, slots=True)
class ClaimVerdict:
    """The per-claim gate outcome — carries the reasons, for the trace and the eval harness."""

    claim: Claim  # confidence populated from the gate signal
    l1: bool
    l2_score: float | None
    l3: bool | None
    escalated: bool
    passed: bool


def _cited_passages(claim: Claim, closure_text_by_anchor: Mapping[str, str]) -> list[str]:
    return [
        closure_text_by_anchor[a] for a in claim.citation_anchor_ids if a in closure_text_by_anchor
    ]


def verify_claim(
    claim: Claim,
    *,
    closure_text_by_anchor: Mapping[str, str],
    allowed_anchor_ids: Sequence[str],
    judge: EntailmentJudge,
    escalation_judge: EntailmentJudge | None = None,
    threshold: float = L2_THRESHOLD,
    band: float = BORDERLINE_BAND,
) -> ClaimVerdict:
    """Run a single claim through L1 then L2 (prose) or L3 (numeric); set its gate confidence."""
    l1 = l1_valid(claim, allowed_anchor_ids)
    if not l1:
        return ClaimVerdict(replace(claim, confidence=0.0), False, None, None, False, False)

    if claim.is_numeric:
        # L1+L3 route: every datum's anchor must be cited *and* reconcile against its source span.
        cited = set(claim.citation_anchor_ids)
        l3 = all(
            d.anchor_id in cited and l3_reconcile(d, closure_text_by_anchor.get(d.anchor_id, ""))
            for d in claim.data
        )
        confidence = 1.0 if l3 else 0.0
        return ClaimVerdict(replace(claim, confidence=confidence), True, None, l3, False, l3)

    # L1+L2 route: prose entailment, with borderline-band escalation (ADR-043).
    passages = _cited_passages(claim, closure_text_by_anchor)
    score = judge.entails(claim.text, passages)
    escalated = False
    if escalation_judge is not None and abs(score - threshold) <= band:
        score = escalation_judge.entails(claim.text, passages)
        escalated = True
    passed = score >= threshold
    return ClaimVerdict(replace(claim, confidence=score), True, score, None, escalated, passed)


def verify(
    claims: Sequence[Claim],
    *,
    closure_text_by_anchor: Mapping[str, str],
    allowed_anchor_ids: Sequence[str],
    judge: EntailmentJudge | None = None,
    escalation_judge: EntailmentJudge | None = None,
    threshold: float = L2_THRESHOLD,
    band: float = BORDERLINE_BAND,
) -> tuple[Answer, list[ClaimVerdict]]:
    """Verify every claim; keep only those that pass; abstain if none survive (ADR-015)."""
    judge = judge or LexicalEntailmentJudge()
    verdicts = [
        verify_claim(
            claim,
            closure_text_by_anchor=closure_text_by_anchor,
            allowed_anchor_ids=allowed_anchor_ids,
            judge=judge,
            escalation_judge=escalation_judge,
            threshold=threshold,
            band=band,
        )
        for claim in claims
    ]
    kept = [v.claim for v in verdicts if v.passed]
    answer = Answer.abstain() if not kept else Answer(abstained=False, claims=kept, reason=None)
    return answer, verdicts


__all__ = [
    "BORDERLINE_BAND",
    "ClaimVerdict",
    "L2_THRESHOLD",
    "LexicalEntailmentJudge",
    "l1_valid",
    "l3_reconcile",
    "verify",
    "verify_claim",
]
