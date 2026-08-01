"""Tier-1 retrieval eval runner (ADR-019/040).

A ``Judgement`` is ``(query_id, anchor_id, parse_version, grade)`` — the ADR-040 unit,
which references a passage by **anchor only** and never copies its text, so the labelled
set lives in-repo and runs in CI with no redistribution problem. A retrieval *run* is a
``{query_id: [ranked anchor ids]}`` map produced by whichever retriever is under test; the
runner scores it against the judgements and returns a :class:`Tier1Report` the ADR-031 G3
gate consumes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from policy_eval.metrics import mrr, ndcg_at_k, recall_at_k

RetrievalRun = Mapping[str, Sequence[str]]  # query_id -> ranked anchor ids


@dataclass(frozen=True, slots=True)
class Judgement:
    """One graded relevance label, anchor-referenced and parse-pinned (ADR-040)."""

    query_id: str
    anchor_id: str
    parse_version: int
    grade: int


@dataclass(frozen=True, slots=True)
class Tier1Report:
    """Mean metrics across the judged queries, plus the ``k`` they were scored at."""

    k: int
    ndcg: float
    mrr: float
    recall: float
    n_queries: int

    def as_metrics(self) -> dict[str, float]:
        return {"ndcg": self.ndcg, "mrr": self.mrr, "recall": self.recall}


def _grades_by_query(judgements: Sequence[Judgement]) -> dict[str, dict[str, int]]:
    grades: dict[str, dict[str, int]] = {}
    for j in judgements:
        grades.setdefault(j.query_id, {})[j.anchor_id] = j.grade
    return grades


def run_tier1(judgements: Sequence[Judgement], run: RetrievalRun, *, k: int = 10) -> Tier1Report:
    """Score a retrieval run against graded judgements; mean over judged queries."""
    grades = _grades_by_query(judgements)
    if not grades:
        return Tier1Report(k=k, ndcg=0.0, mrr=0.0, recall=0.0, n_queries=0)

    ndcgs: list[float] = []
    mrrs: list[float] = []
    recalls: list[float] = []
    for query_id, query_grades in grades.items():
        ranked = list(run.get(query_id, []))
        ndcgs.append(ndcg_at_k(ranked, query_grades, k))
        mrrs.append(mrr(ranked, query_grades))
        recalls.append(recall_at_k(ranked, query_grades, k))

    n = len(grades)
    return Tier1Report(
        k=k,
        ndcg=sum(ndcgs) / n,
        mrr=sum(mrrs) / n,
        recall=sum(recalls) / n,
        n_queries=n,
    )


__all__ = ["Judgement", "RetrievalRun", "Tier1Report", "run_tier1"]
