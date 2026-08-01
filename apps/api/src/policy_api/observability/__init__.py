"""AI/RAG observability (ADR-033) — governed by Chain E discipline (I7).

Every AI request can be traced end-to-end (retrieval set → reranked passages → structured
claims → L1/L2 outcome → abstention → model + tokens/cost), feeding both the eval harness
and cost telemetry. The trace stores **anchors and hashes, never passage text** — the same
residency discipline ADR-040 applies to the eval corpus, applied here so the telemetry
backend never becomes an un-governed resting place for controlled content.
"""

from policy_api.observability.trace import AiRequestTrace, ClaimTrace, Tracer

__all__ = ["AiRequestTrace", "ClaimTrace", "Tracer"]
