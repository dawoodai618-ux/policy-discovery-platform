"""Grounded single-doc AI serving path — the MVP boundary (B3 / M7).

This package is the generation half of the modular monolith: it takes the ADR-035 closure that
``policy_api.retrieval`` produced and turns it into a verified, cited answer under the full
L1+L2/L3 grounding gate (ADR-015/043/046), re-checks rights at the boundary (ADR-039), streams
claim-by-claim after verification (ADR-047), and caches entitlement-bearing answers (ADR-048).

Real logic, seam-only transport: the SSE/FastAPI endpoint, the Temporal async-export job, and the
Redis cache backend are marked seams (as Temporal/microVM/PDF.js-canvas were in M4/M6). The
enforcing G3 Tier-2 *gate wiring* lands here; its binding *baseline* stays synthetic until
eval-panel wave 2 (open #10), exactly as ADR-055 did for Tier-1 (ADR-057).
"""
