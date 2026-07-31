---
name: policy-papers-platform
description: Multi-phase project to plan/build an AI-powered policy-papers discovery platform for WIT/LUMS
metadata: 
  node_type: memory
  type: project
  originSessionId: c9f429eb-2a96-4586-9112-e33b65e34347
  modified: 2026-07-20T20:44:02.321Z
---

User is planning a world-class, AI-powered database & discovery platform for policy papers.

- **Primary purpose:** accelerate research at WIT, LUMS (Lahore University of Management Sciences).
- **Commercial model:** subscription access for external research institutions, think tanks, government agencies, other universities.
- **Positioning:** modern best-in-class UX + AI features that speed up how researchers find, read, and synthesize policy literature.
- **User's stance:** acts as senior software architect / tech lead — research-driven, documents reasoning, plans before building.
- **Build is phased.** Phase 1 (research Claude Code best practices for building a complex multi-component project) is **complete** — output saved to `C:\Users\26020383\CLAUDE_CODE_BEST_PRACTICES.md` (cites Anthropic official docs). Later phases likely cover actual architecture/design and implementation.

**Architecture-planning workflow is now live** (set up 2026-07-21). A multi-session, phased planning workflow uses markdown files as shared cross-session memory under `C:\Users\26020383\Desktop\AI powered policy database\plan\`:
- `00_PROGRESS.md` (status board + handoff notes — read first each session), `00_PLAN_OF_PHASES.md` (6-phase plan + mandatory per-phase method), `00_PROJECT_BRIEF.md` (durable project context), `decisions/ADR.md` (decision log).
- Phases: 1 requirements → 2 data → 3 AI/ML → 4 application/platform → 5 infra/stack → 6 coherency+final `ARCHITECTURE_PLAN.md`. Each phase: re-read all prior files from disk, research, self-interrogate (argue ≥2 options), log ADRs, write output, update progress, then STOP for user review.

**How to apply:** When resuming, ALWAYS re-read the `plan/` files from disk (not memory) before continuing a phase. Greenfield (no repo yet). Recommend a monorepo when the build begins. Best-practices manual: `C:\Users\26020383\CLAUDE_CODE_BEST_PRACTICES.md`.
