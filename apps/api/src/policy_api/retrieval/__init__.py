"""Four-stage retrieval (ADR-013): filtered hybrid → RRF → cross-encoder rerank → parent expand.

Replaces the M1 ``policy_api.slice`` vector-only pass-through (ADR-052 revisit trigger). Every
pluggable component sits behind a ``policy_schema`` Protocol with a deterministic local default
here; the hosted embedder/reranker and the pgvector iterative-scan path are the real seams,
exercised in skip-guarded live tests (ADR-055).
"""
