---
name: integration-check
description: >
  Audit that milestones built so far integrate as the architecture intends, with
  no dropped requirements or drift. Use periodically and at the end of the build.
---

# Integration check

Read IMPLEMENTATION_PLAN.md, ARCHITECTURE_PLAN.md, plan/decisions/ADR.md. Don't write
features — audit. Run the full test suite. Check that milestones built so far
integrate as the architecture intends, that no plan requirement was quietly
dropped, and that the code matches the ADR decisions. List any drift, gaps, or
dead ends, propose fixes, and stop.
