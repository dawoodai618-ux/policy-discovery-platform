"""In-process BM25 — the ADR-013 lexical arm's deterministic local default.

Real deployments use Postgres FTS / ParadeDB migrating to OpenSearch (the stack table); this
is the CI default behind the ``LexicalStore`` Protocol, faithful to the two properties M5
depends on: (1) it ranks by BM25 so hybrid fusion has a genuine keyword signal, and (2) its
``search`` honours ``allowed_passage_ids`` — the ADR-012 mandatory predicate — so forbidden
content is filtered **before** it can reach fusion, never post-filtered after ranking.

The text indexed here is the ADR-051 *augmented* text when the caller passes it (contextual
BM25 — the half of contextual retrieval that carries most of the published gain); anchors and
citations are unaffected, because this store returns passage ids, never text.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from policy_schema.interfaces import LexicalHit

_TOKEN = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class InMemoryBM25:
    """A tiny, deterministic BM25 index (Okapi, k1=1.5, b=0.75) over passage text."""

    def __init__(self, *, k1: float = 1.5, b: float = 0.75) -> None:
        self._k1 = k1
        self._b = b
        self._docs: dict[str, list[str]] = {}
        self._df: dict[str, int] = {}
        self._avg_len = 0.0

    def index(self, items: Sequence[tuple[str, str]]) -> None:
        for passage_id, text in items:
            if passage_id in self._docs:
                for term in set(self._docs[passage_id]):
                    self._df[term] -= 1
            tokens = _tokenize(text)
            self._docs[passage_id] = tokens
            for term in set(tokens):
                self._df[term] = self._df.get(term, 0) + 1
        total = sum(len(t) for t in self._docs.values())
        self._avg_len = total / len(self._docs) if self._docs else 0.0

    def _idf(self, term: str) -> float:
        n = len(self._docs)
        df = self._df.get(term, 0)
        # Standard BM25 idf with the +1 that keeps it non-negative.
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def _score(self, query_terms: Sequence[str], tokens: Sequence[str]) -> float:
        if not tokens:
            return 0.0
        length = len(tokens)
        freqs: dict[str, int] = {}
        for term in tokens:
            freqs[term] = freqs.get(term, 0) + 1
        score = 0.0
        for term in query_terms:
            tf = freqs.get(term, 0)
            if tf == 0:
                continue
            denom = tf + self._k1 * (1 - self._b + self._b * length / (self._avg_len or 1.0))
            score += self._idf(term) * (tf * (self._k1 + 1)) / denom
        return score

    def search(
        self, query: str, k: int, allowed_passage_ids: frozenset[str] | None = None
    ) -> list[LexicalHit]:
        """Top-``k`` by BM25 among the *permitted* passages (ADR-012 predicate applied first)."""
        query_terms = _tokenize(query)
        hits: list[LexicalHit] = []
        for passage_id, tokens in self._docs.items():
            if allowed_passage_ids is not None and passage_id not in allowed_passage_ids:
                continue  # predicate applied BEFORE ranking, not after (ADR-013/050)
            score = self._score(query_terms, tokens)
            if score > 0.0:
                hits.append((passage_id, score))
        hits.sort(key=lambda h: (-h[1], h[0]))
        return hits[:k]


__all__ = ["InMemoryBM25"]
