---
name: backlog
description: >
  Turn the final ARCHITECTURE_PLAN.md into IMPLEMENTATION_PLAN.md (ordered build
  backlog) and a repo CLAUDE.md. Use once, after the plan is approved, before coding.
---

# Generate the build backlog + repo config

Read ARCHITECTURE_PLAN.md and plan/decisions/ADR.md in full. Produce two files, no
implementation code yet:

1. IMPLEMENTATION_PLAN.md — ordered, dependency-aware milestones, each with small
   tasks and explicit "done" criteria (incl. which tests must pass). Sequencing:
   - Milestone 0 = repo skeleton only: structure, dependency management, test
     runner, lint/format, CI, one trivial passing test.
   - Milestone 1 = thin end-to-end vertical slice at trivial scale: ingest one
     policy paper → embed → store → retrieve → grounded cited answer.
   - Order later milestones by dependency and risk reduction.
   - Flag any milestone depending on an unresolved open question; don't guess.

2. CLAUDE.md (repo root) — stack + versions, how to run/test/lint, conventions,
   directory layout, pointers to ARCHITECTURE_PLAN.md and plan/decisions/ADR.md as the
   source of truth.

Then stop and walk me through the milestone order to approve or reorder.
