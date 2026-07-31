---
name: calibrate
description: >
  Audit CLAUDE.md and every skill/prompt file against the actual codebase and
  correct drift — real commands, paths, versions, conventions. Use after the repo
  skeleton exists and periodically as code evolves.
---

# Calibrate prompts against the codebase

Explore the actual repo — directory structure, dependency/lock files, test and
lint config, CI, naming conventions, how things are actually run.

Then read CLAUDE.md and every file under .claude/skills/. For each, check against
reality: are run/test/lint commands correct? do paths, module names, and layout
match? are stack versions accurate? do stated conventions match the code? does any
instruction assume something no longer true?

Produce a short report of every mismatch (prompt file → what it claims → what the
codebase shows) with the exact edit for each. Then STOP and let me approve before
changing any skill or CLAUDE.md file.
