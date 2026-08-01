---
name: next-milestone
description: >
  Implement the next milestone from IMPLEMENTATION_PLAN.md, test-first, with a
  stop-and-review checkpoint. Use once per session during the build.
---

# Build the next milestone

Read CLAUDE.md, IMPLEMENTATION_PLAN.md, ARCHITECTURE_PLAN.md, plan/decisions/ADR.md.
Tell me which milestone is next and its "done" criteria.

Then implement that milestone ONLY:
1. Plan first — list files you'll touch and the approach, show me before coding.
2. Test-first where feasible — write tests that define "done," then code, then run
   to green. Run lint.
3. If anything contradicts the plan or is ambiguous, STOP and ask. If a real
   design decision comes up, add it to plan/decisions/ADR.md.

When done: update IMPLEMENTATION_PLAN.md, commit, summarize the diff for review,
and stop. Do not start the next milestone.
