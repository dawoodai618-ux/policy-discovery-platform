"""policy-eval — the two-tier eval harness and the release-gate spine (ADR-019/031/040).

* Tier-1 retrieval metrics + runner (:mod:`policy_eval.metrics`, :mod:`policy_eval.tier1`).
* Tier-2 generation runner (:mod:`policy_eval.tier2`).
* Anchor-only golden loaders (:mod:`policy_eval.goldens`).
* The gate harness — ``enforce`` with no override, plus the G1/G2/G3 checks
  (:mod:`policy_eval.gate`).

Labels are the domain panel's job (ADR-040); the goldens shipped here are a tiny
placeholder set that exercises the mechanism, not the real wave-1 corpus.
"""

from policy_eval.bakeoff import BakeoffResult, Candidate, run_bakeoff
from policy_eval.filtered_recall import (
    FilteredRecallReport,
    ProfileRecall,
    measure_filtered_recall,
)
from policy_eval.gate import (
    GateBlocked,
    GateResult,
    enforce,
    entitlement_gate,
    eval_gate,
    isolation_gate,
    should_cutover,
)
from policy_eval.goldens import load_tier1_judgements, load_tier2_goldens
from policy_eval.tier1 import Judgement, Tier1Report, run_tier1
from policy_eval.tier2 import GoldenAnswer, Tier2Report, run_tier2

__version__ = "0.1.0"

__all__ = [
    "BakeoffResult",
    "Candidate",
    "FilteredRecallReport",
    "GateBlocked",
    "GateResult",
    "GoldenAnswer",
    "Judgement",
    "ProfileRecall",
    "Tier1Report",
    "Tier2Report",
    "__version__",
    "enforce",
    "entitlement_gate",
    "eval_gate",
    "isolation_gate",
    "load_tier1_judgements",
    "load_tier2_goldens",
    "measure_filtered_recall",
    "run_bakeoff",
    "run_tier1",
    "run_tier2",
    "should_cutover",
]
