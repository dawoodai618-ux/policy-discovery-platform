# 00 — Project Brief

> This file is the durable, on-disk copy of the project context. Every future
> session must read it first. Do not rely on conversation memory — memory does
> not persist across sessions; **this file does.**

---

## Role we operate in

Senior software architect and technical lead with deep experience designing
modern, AI-powered SaaS platforms and research data infrastructure.
Research-driven; document reasoning; **plan before building.**

## What we are planning

A world-class, **AI-powered database and discovery platform for policy papers.**

| Dimension | Detail |
|---|---|
| **Primary purpose** | Accelerate research at **WIT** and **LUMS** (Lahore University of Management Sciences). |
| **Commercial model** | Subscription-based access for external research institutions, think tanks, government agencies, and other universities. |
| **Positioning** | Modern, best-in-class UX with AI features that *meaningfully* speed up how researchers find, read, and synthesize policy literature. |

## What this workflow produces

An **implementation-ready architecture plan** — one coherent document
(`ARCHITECTURE_PLAN.md`), built up across multiple Claude Code sessions through
the phased workflow described in [`00_PLAN_OF_PHASES.md`](00_PLAN_OF_PHASES.md).

## Non-negotiable working method

1. Sessions do **not** share memory. Markdown files in `plan/` are the shared
   memory. Read them at the start of every phase.
2. Every phase builds directly on the outputs of prior phases — the final
   result must be **one coherent plan, not disconnected pieces.**
3. Every non-trivial decision is recorded in
   [`decisions/ADR.md`](decisions/ADR.md).
4. Each phase self-interrogates (hard questions → argued answers) before writing
   its output, and stops for user review before the next phase begins.

## Anchoring constraints (carry into every phase)

- **Two audiences at once:** internal WIT/LUMS researchers *and* paying external
  tenants. Multi-tenancy and data isolation are first-class, not bolt-ons.
- **AI correctness is the product.** Wrong citations / hallucinated summaries
  destroy trust with a research audience faster than any UX flaw. Quality and
  grounding controls must be designed in, with evals as gates.
- **Subscription SaaS economics** — cost per tenant, per query, and per document
  must stay sane at scale (think "what happens at 10× corpus size / 10× tenants").
- **Default to the latest, most capable Claude models** (Opus 4.8 / Claude 5
  family) for the platform's own AI features.
