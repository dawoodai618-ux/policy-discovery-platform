---
name: gap-analysis
description: >
  Stress-test ARCHITECTURE_PLAN.md against the 2026 state of the art for
  AI-powered research/policy databases and produce GAP_ANALYSIS.md. Use when the
  plan is final and needs external validation before implementation.
---

# Gap analysis: validate against world-class practice

Read ARCHITECTURE_PLAN.md and plan/decisions/ADR.md in full. Your job is NOT to approve
the plan — find where it falls short of world-class before we build.

Use web search extensively. Benchmark against current best practices and real
systems (hybrid search + reranking, RAG citation grounding, RAG evaluation
frameworks, multi-tenant isolation, OCR/metadata quality, and leading products
like Elicit / Consensus / Semantic Scholar). For heavy exploration, delegate to
subagents so research areas run in parallel.

Method:
1. Research each area, cite sources.
2. Rate our plan per area: meets bar / partial / gap / missing.
3. Self-interrogate: "where does this produce a mediocre product? what fails at
   10x scale? what would a skeptical expert reviewer flag?" Answer each, arguing
   at least two options.
4. Propose a concrete, specific fix per weakness.

Output GAP_ANALYSIS.md: prioritized findings (Critical / Important / Nice-to-have),
each with the gap, the evidence it's measured against, and the recommended change.
Then propose edits to ARCHITECTURE_PLAN.md and new ADR entries.

Do NOT edit the plan. Produce the gap analysis, then STOP and walk me through the
Critical findings for approval.
