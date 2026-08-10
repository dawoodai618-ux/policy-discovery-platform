"""End-to-end grounded generation over the REAL stack + a REAL Claude Opus 4.8 call.

Skips when Postgres is down (via the `ingested` fixture) or ANTHROPIC_API_KEY is unset.
Asserts the two headline M1 "done when" criteria on the generation half: a cited answer whose
citation resolves to the correct passage, and abstention on a deliberately unanswerable query.
"""

from __future__ import annotations

import os

import pytest
from policy_api.slice.config import load_dotenv
from policy_api.slice.embedding import BgeEmbedding
from policy_api.slice.generate import ClaudeGenerator
from policy_api.slice.pipeline import answer_query
from policy_api.slice.stores import PostgresStore

load_dotenv()
# `live`, like the other real-vendor suites: these spend real tokens against a hosted model, so an
# unfunded/unreachable account is "not exercised", not a regression (see the repo-root conftest).
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not os.environ.get("ANTHROPIC_API_KEY"),
        reason="ANTHROPIC_API_KEY not set — the generation path needs a real Claude call",
    ),
]


def test_answer_is_cited_and_the_citation_resolves(
    ingested: PostgresStore, embedder: BgeEmbedding
) -> None:
    answer, context = answer_query(
        "What emissions reduction target is recommended?",
        ingested,
        embedder,
        ClaudeGenerator(),
        k=5,
    )
    assert not answer.abstained
    assert answer.claims
    closure_ids = {p.anchor.anchor_id for p in context.closure}
    for claim in answer.claims:
        assert claim.citation_anchor_ids  # every claim is cited
        assert all(a in closure_ids for a in claim.citation_anchor_ids)  # L1 held
    assert any("45" in claim.text for claim in answer.claims)  # the actual target


def test_unanswerable_query_abstains(ingested: PostgresStore, embedder: BgeEmbedding) -> None:
    answer, _ = answer_query(
        "What tax on tobacco products does the brief recommend?",
        ingested,
        embedder,
        ClaudeGenerator(),
        k=5,
    )
    assert answer.abstained
