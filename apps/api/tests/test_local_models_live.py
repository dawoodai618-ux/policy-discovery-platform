"""Real local weights: NLI judge, BGE reranker, Ollama generator (ADR-059) — skip-guarded.

The deterministic suite proves the *wiring*; this proves the components actually do their job, in
the same spirit as the M1 real-Claude and M4 real-embedder live paths. Each guard is an
``importorskip`` on the optional extra, so a bare CI installs nothing and skips; the repo-root
conftest additionally turns a first-run download failure or a stopped Ollama daemon into a skip.

Run them with::

    uv sync --extra local-models
    ollama serve && ollama pull qwen3:4b     # for the generator test only
    uv run pytest -m live apps/api/tests/test_local_models_live.py
"""

from __future__ import annotations

import pytest
from policy_api.generation.extractive import ExtractiveGenerator

pytestmark = pytest.mark.live

_SOURCE = "The fiscal deficit rose to 5.2 percent of GDP in 2023."
_SUPPORTED = "The deficit reached 5.2 percent of GDP in 2023."
_UNSUPPORTED = "Unemployment reached eleven percent in 2023."


def test_nli_judge_separates_entailed_from_unsupported_claims() -> None:
    pytest.importorskip("torch", reason="local-models extra not installed")
    pytest.importorskip("transformers", reason="local-models extra not installed")
    from policy_api.generation.nli import NliEntailmentJudge

    judge = NliEntailmentJudge()

    supported = judge.entails(_SUPPORTED, [_SOURCE])
    unsupported = judge.entails(_UNSUPPORTED, [_SOURCE])

    # The property L2 depends on. The absolute values calibrate the ADR-043 threshold band against
    # the ADR-060 set; the *ordering* is what makes the judge fit for purpose at all.
    assert supported > unsupported
    assert supported >= 0.6
    assert unsupported < 0.5


def test_nli_judge_scores_a_verbatim_extractive_claim_near_certainty() -> None:
    """The extractive arm's claims are spans of their own citation, so L2 must clear them."""
    pytest.importorskip("torch", reason="local-models extra not installed")
    pytest.importorskip("transformers", reason="local-models extra not installed")
    from policy_api.generation.nli import NliEntailmentJudge

    context = f"[a1] {_SOURCE}"
    claims = ExtractiveGenerator().generate("fiscal deficit GDP", context, ["a1"])
    assert claims

    judge = NliEntailmentJudge()
    assert judge.entails(claims[0].text, [_SOURCE]) >= 0.8


def test_nli_judge_catches_fabrications_the_lexical_judge_waves_through() -> None:
    """Why ADR-059's judge swap is an upgrade and not a cost-driven compromise.

    The lexical judge scores term overlap, so a claim that reuses the source's vocabulary while
    inverting its meaning scores *high*. These are the three ways that fails, and they are the
    failure modes that matter most for a policy platform: a wrong figure, a negation, and a
    grammatical scramble. Each is a fabrication a reader would act on.

    Measured on this pair (source vs claim), lexical/NLI:
        wrong number 8.7 vs 5.2   0.83 / 0.00
        negated claim             0.62 / 0.00
        swapped subject           1.00 / 0.15
    """
    pytest.importorskip("torch", reason="local-models extra not installed")
    pytest.importorskip("transformers", reason="local-models extra not installed")
    from policy_api.generation.nli import NliEntailmentJudge
    from policy_api.generation.verify import LexicalEntailmentJudge

    fabrications = [
        "The fiscal deficit rose to 8.7 percent of GDP in 2023.",  # wrong figure
        "The fiscal deficit did not rise in 2023.",  # negation
        "GDP rose to 5.2 percent of the fiscal deficit in 2023.",  # swapped subject
    ]
    nli = NliEntailmentJudge()
    lexical = LexicalEntailmentJudge()
    threshold = 0.6  # the conservative launch threshold (ADR-043)

    for claim in fabrications:
        assert nli.entails(claim, [_SOURCE]) < threshold, f"NLI let through: {claim}"
    # And the reason the swap was worth making: the judge it replaces does not.
    assert any(lexical.entails(claim, [_SOURCE]) >= threshold for claim in fabrications)

    # The mirror case — a faithful paraphrase must still clear, or the judge is merely strict.
    assert nli.entails(_SUPPORTED, [_SOURCE]) >= threshold


def test_bge_reranker_puts_the_relevant_passage_first() -> None:
    pytest.importorskip("fastembed", reason="local-models extra not installed")
    from policy_api.retrieval.bge import BgeReranker

    candidates = [
        ("p-irrelevant", "The report was published in March 2024."),
        ("p-relevant", _SOURCE),
        ("p-other", "Emissions fell by 12 percent between 2019 and 2023."),
    ]
    ranked = BgeReranker().rerank("what was the fiscal deficit as a share of GDP?", candidates)

    assert [pid for pid, _score in ranked][0] == "p-relevant"
    assert len(ranked) == len(candidates)  # rerank reorders, never drops


def test_ollama_generates_claims_cited_to_supplied_anchors() -> None:
    from policy_api.generation.ollama import OllamaGenerator

    context = f"[a1] {_SOURCE}\n\n[a2] Emissions fell by 12 percent between 2019 and 2023."
    claims = OllamaGenerator().generate(
        "What was the fiscal deficit in 2023?", context, ["a1", "a2"]
    )

    assert claims, "a supported question should not come back empty"
    # Not an L1 substitute — L1 runs in the pipeline. This asserts the model is usable at all:
    # it returned the schema-shaped output and cited from the supplied set.
    assert any(set(c.citation_anchor_ids) & {"a1", "a2"} for c in claims)


def test_ollama_abstains_when_the_sources_do_not_answer() -> None:
    from policy_api.generation.ollama import OllamaGenerator

    context = f"[a1] {_SOURCE}"
    claims = OllamaGenerator().generate("What is the boiling point of mercury?", context, ["a1"])
    assert claims == []
