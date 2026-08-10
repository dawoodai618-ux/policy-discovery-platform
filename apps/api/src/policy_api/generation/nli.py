"""L2 entailment on a local NLI cross-encoder — the default judge under ADR-059.

L2 asks one question: *is this claim entailed by the passages it cites?* That is natural-language
inference, and NLI cross-encoders are trained on exactly it. Using one here instead of prompting a
general-purpose generative model buys three things the architecture already wanted:

* **Determinism.** Same claim, same passages, same score. The enforcing G3 Tier-2 gate becomes
  reproducible in CI (ADR-031), which a sampled hosted judge could never be, and a judge swap can
  itself be eval-gated through the ADR-011 blue/green cutover.
* **Residency.** The claim and its passages never leave the process, so the judge needs no entry in
  the Chain E egress column at all (ADR-041).
* **Cost.** Zero marginal cost per verification, so ADR-032's rule — never lower the correctness
  floor to save money — stops being a live tension. L2 runs on every claim, always.

The judge only *scores*; the L2 layer owns the threshold and the ADR-043 borderline band
(``generation.verify``). That separation is unchanged from the Haiku-tier design.

The model is an optional dependency (``policy-api[local-models]``), exactly as ``fastembed`` is for
the M4 live path: a bare CI installs neither and runs ``LexicalEntailmentJudge``. Import of this
module never requires torch — the heavy imports are inside ``__init__``.
"""

from __future__ import annotations

from collections.abc import Sequence

# Default judge weights. A base-size NLI cross-encoder is ~400 MB and scores a claim in tens of
# milliseconds on CPU, which is what makes running L2 on every claim affordable.
DEFAULT_NLI_MODEL = "cross-encoder/nli-deberta-v3-base"

# Premises longer than the encoder's window are truncated by the tokenizer. We score passages
# individually as well as jointly (see `entails`), so truncation degrades a joint score rather than
# silently dropping a passage from consideration entirely.
_MAX_LENGTH = 512


def _entailment_index(id2label: dict[int, str]) -> int:
    """Find the entailment logit **by label name**, never by position.

    Label order is not standardised across NLI checkpoints — ``roberta-large-mnli`` orders
    (contradiction, neutral, entailment) while ``cross-encoder/nli-deberta-v3-base`` orders
    (contradiction, entailment, neutral). Hardcoding an index silently turns the judge into a
    *contradiction* detector on the wrong checkpoint: it would score faithful claims near zero and
    the gate would abstain on everything. Resolving by name makes a model swap safe.
    """
    for index, label in id2label.items():
        if label.lower().startswith("entail"):
            return int(index)
    raise ValueError(f"no entailment label in {sorted(id2label.values())} — not an NLI checkpoint")


class NliEntailmentJudge:
    """Scores P(claim entailed by cited passages) with a local cross-encoder (ADR-059)."""

    name = "nli-cross-encoder"

    def __init__(self, model_id: str = DEFAULT_NLI_MODEL, *, device: str = "cpu") -> None:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:  # pragma: no cover - exercised by the optional-dep skip
            raise ImportError(
                "NliEntailmentJudge needs the local-models extra: "
                "`uv sync --extra local-models` (transformers + torch)"
            ) from exc

        self._torch = torch
        self._tokenizer = AutoTokenizer.from_pretrained(model_id)
        self._model = AutoModelForSequenceClassification.from_pretrained(model_id).to(device)
        self._model.eval()
        self._device = device
        self._entail = _entailment_index(dict(self._model.config.id2label))
        self.version = model_id

    def _score_pairs(self, premises: Sequence[str], hypothesis: str) -> list[float]:
        torch = self._torch
        encoded = self._tokenizer(
            list(premises),
            [hypothesis] * len(premises),
            truncation=True,
            max_length=_MAX_LENGTH,
            padding=True,
            return_tensors="pt",
        ).to(self._device)
        with torch.no_grad():
            logits = self._model(**encoded).logits
        probabilities = torch.softmax(logits, dim=-1)[:, self._entail]
        scores: list[float] = [float(p) for p in probabilities]
        return scores

    def entails(self, claim_text: str, passages: Sequence[str]) -> float:
        """Return the best entailment probability over the cited passages.

        Each passage is scored on its own **and**, when a claim cites more than one, all of them
        jointly. Both are needed and neither alone suffices: a claim supported by one passage must
        not be diluted by irrelevant co-cited text (which the per-passage score protects against),
        while a claim entailed only by the *conjunction* of two passages is invisible to any
        per-passage score (which the joint premise catches). Taking the maximum accepts a claim
        that any admissible reading of its citations supports.
        """
        texts = [p for p in passages if p.strip()]
        if not texts or not claim_text.strip():
            return 0.0
        premises = list(texts)
        if len(texts) > 1:
            premises.append("\n\n".join(texts))
        return max(self._score_pairs(premises, claim_text))


def try_default_judge() -> NliEntailmentJudge | None:
    """Return an :class:`NliEntailmentJudge` if the extra is installed and weights load, else None.

    Callers use this to prefer the real judge and fall back to the deterministic lexical one
    without making the optional dependency mandatory.
    """
    try:
        return NliEntailmentJudge()
    except Exception:  # noqa: BLE001 - missing extra, no weights cached, or offline
        return None


__all__ = ["DEFAULT_NLI_MODEL", "NliEntailmentJudge", "try_default_judge"]
