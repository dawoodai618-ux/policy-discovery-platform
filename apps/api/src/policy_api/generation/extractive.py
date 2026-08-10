"""Extractive generation — the correctness *floor*, with no model of any kind (ADR-059).

Every other generator in this package asks a language model for claims and then checks them.
This one inverts that: it selects sentences **verbatim** out of the supplied context and emits each
as a claim cited to the anchor of the passage it was taken from. The consequence is the point —

* **L1 holds by construction.** A claim's citation is not something the generator *asserted* and
  L1 then validated; it is the identity of the passage the text was physically copied out of. There
  is no code path that can produce a claim citing an anchor it did not come from (ADR-004/015).
* **L2 is trivially satisfied**, because a verbatim span is entailed by the passage containing it.
  The L2 layer still runs — the gate is never skipped (ADR-032) — it simply always passes here.
* **Fabrication is not merely unlikely, it is unrepresentable.** The generator has no generative
  capacity to fabricate with.

What it gives up is fluency: output is stitched source sentences, not prose, and it cannot
paraphrase, synthesise across passages, or answer a question whose answer is implied rather than
stated. That is a real quality ceiling, measured on the ADR-014 bake-off harness against the
ADR-060 ground truth like any other arm — not assumed.

It is the default generator wherever a model is unavailable (zero-budget deployments, CI, a free
host with no room for weights) and the honest baseline every model arm must beat.

Selection is deterministic: sentences are scored by IDF-weighted overlap with the query, where IDF
is computed over the passages *in this context*, so ubiquitous terms discount themselves without a
stopword list. Below ``min_score`` nothing is emitted and the pipeline abstains — an unanswerable
query yields no claims rather than the least-bad sentence.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from policy_schema.models import Claim

from policy_api.retrieval.lexical import _tokenize

# Mirrors the ``[anchor] text`` rendering that ``generation.pipeline._render_context`` produces.
# Kept in lockstep with it: this is the one place a generator reads the context back apart.
_CONTEXT_LINE = re.compile(r"^\[(?P<anchor>[^\]]+)\]\s*(?P<text>.*)$")

# Sentence boundary: terminal punctuation followed by whitespace and an opening character. The
# trailing whitespace requirement is what keeps "5.2 percent" and "1,200.75" intact, which matters
# because numeric spans are exactly what the ADR-046 L3 path reconciles.
_SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z"“(\[])')

# A fragment this short is an abbreviation artefact ("U.S. ", "Fig. "), not a sentence; it is
# merged forward rather than emitted as a claim.
_MIN_SENTENCE_CHARS = 25


def _split_sentences(text: str) -> list[str]:
    """Split into sentences, merging abbreviation fragments forward. Preserves text verbatim."""
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(text.strip()) if p.strip()]
    if not parts:
        return []
    merged: list[str] = []
    for part in parts:
        if merged and len(merged[-1]) < _MIN_SENTENCE_CHARS:
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    return merged


def parse_context(context: str) -> list[tuple[str, str]]:
    """Read the rendered supplied context back into ``(anchor_id, passage_text)`` pairs."""
    pairs: list[tuple[str, str]] = []
    for line in context.splitlines():
        match = _CONTEXT_LINE.match(line.strip())
        if match:
            pairs.append((match.group("anchor"), match.group("text")))
    return pairs


def _bm25_idf(n: int, doc_freq: int) -> float:
    """BM25's IDF — the same weighting the lexical arm already uses (``retrieval.lexical``).

    Chosen over a plain ``log(n/df)`` for its behaviour at the extremes that matter here: a term in
    *every* passage tends to zero (it discriminates nothing), an unseen term is maximal, and it
    stays defined for a single-passage context.
    """
    return math.log(1 + (n - doc_freq + 0.5) / (doc_freq + 0.5))


def _idf(passages: Sequence[str]) -> tuple[dict[str, float], float]:
    """Per-term IDF over the supplied passages, plus the weight of a term appearing in none.

    The second value is what makes abstention work. Scoring only the terms a context *happens to
    contain* lets a query whose real subject is absent still score highly on its incidental
    function words — in a three-passage context "of" is statistically rare, so "the boiling point
    of mercury" would look like a 100% match on a fiscal-policy corpus. Charging every uncovered
    query term the maximum weight makes the score answer the right question: how much of what the
    user *asked about* is actually present here?
    """
    n = len(passages)
    doc_freq: dict[str, int] = {}
    for text in passages:
        for term in set(_tokenize(text)):
            doc_freq[term] = doc_freq.get(term, 0) + 1
    return {term: _bm25_idf(n, df) for term, df in doc_freq.items()}, _bm25_idf(n, 0)


class ExtractiveGenerator:
    """Selects verbatim source sentences as claims; cannot fabricate (ADR-059).

    ``min_score`` is the abstention lever: it is the fraction of the query's *informative* mass a
    sentence must cover to be worth emitting. Raising it abstains more readily, which is the
    conservative direction ADR-043 asks for at launch.
    """

    name = "extractive"
    version = "1"

    def __init__(self, *, max_claims: int = 3, min_score: float = 0.2) -> None:
        self._max_claims = max_claims
        self._min_score = min_score

    def generate(self, query: str, context: str, allowed_anchor_ids: Sequence[str]) -> list[Claim]:
        allowed = set(allowed_anchor_ids)
        # Anchors outside the closure are dropped here rather than left for L1 to reject: this
        # generator's contract is that it *only* copies from what it was given.
        pairs = [(a, t) for a, t in parse_context(context) if a in allowed]
        if not pairs:
            return []

        idf, absent_weight = _idf([text for _anchor, text in pairs])
        query_terms = set(_tokenize(query))
        # Uncovered terms count against the score at full weight — see `_idf`.
        query_mass = sum(idf.get(term, absent_weight) for term in query_terms)
        if query_mass <= 0.0:
            return []

        scored: list[tuple[float, int, int, str, str]] = []
        for passage_index, (anchor, text) in enumerate(pairs):
            for sentence_index, sentence in enumerate(_split_sentences(text)):
                covered = query_terms & set(_tokenize(sentence))
                score = sum(idf.get(term, 0.0) for term in covered) / query_mass
                if score >= self._min_score:
                    # passage/sentence index break ties deterministically, preserving source order.
                    scored.append((score, passage_index, sentence_index, anchor, sentence))

        scored.sort(key=lambda row: (-row[0], row[1], row[2]))

        claims: list[Claim] = []
        seen: set[str] = set()
        for _score, _pi, _si, anchor, sentence in scored:
            if sentence in seen:
                continue
            seen.add(sentence)
            claims.append(Claim(text=sentence, citation_anchor_ids=[anchor]))
            if len(claims) >= self._max_claims:
                break
        return claims


__all__ = ["ExtractiveGenerator", "parse_context"]
