# Policy-DB Claude Code Skill Pipeline

Nine Claude Code skills that drive the whole project — from architecture planning,
through validation, to the build — using a "files as memory across sessions"
workflow. Invoke each by typing `/name` in Claude Code, or let Claude auto-invoke
it when the task matches the skill's description.

## Install

Unzip so that the `.claude/skills/` folder lands at the root of your project repo.
Final layout:

```
your-repo/
  .claude/
    skills/
      setup-planning/SKILL.md
      next-phase/SKILL.md
      coherency-review/SKILL.md
      gap-analysis/SKILL.md
      backlog/SKILL.md
      calibrate/SKILL.md
      vertical-slice/SKILL.md
      next-milestone/SKILL.md
      integration-check/SKILL.md
```

Type `/` in Claude Code to confirm the commands appear.

## Run order (use a FRESH session per step)

### Planning
1. `/setup-planning` — scaffolds `/plan`, the phase plan, and the ADR log. Review and adjust.
2. `/next-phase` — run once per session until Phases 1–5 are complete. Answer its open questions between runs.
3. `/coherency-review` — produces `ARCHITECTURE_PLAN.md`.

### Validation
4. `/gap-analysis` — produces `GAP_ANALYSIS.md`; review the Critical findings.
5. Fold accepted findings in — paste `PROMPT_fold-findings.md` (not a skill; fill in your choices).
6. Resolve open questions (corpus size, budget, cloud vs on-prem, compliance, paper licensing) and get supervisor sign-off.

### Build
7. `/backlog` — produces `IMPLEMENTATION_PLAN.md` + repo `CLAUDE.md`; approve milestone order.
8. `/next-milestone` — run it for Milestone 0 (repo skeleton).
9. `/calibrate` — first run, right after the skeleton, so `CLAUDE.md` and skills match real code.
10. `/vertical-slice` — Milestone 1; check its output against the spine spec in the skill.
11. `/next-milestone` — repeat once per session for every remaining milestone.
12. `/integration-check` and `/calibrate` — drop in every few milestones and again at the end.

## Two habits that matter most
- **Fresh session per step** — forces Claude to reload state from disk instead of drifting on stale context.
- **Review the diff yourself** at each milestone boundary before continuing.

Keep `ARCHITECTURE_PLAN.md`, `CLAUDE.md`, and `decisions/ADR.md` honest — they are
the source of truth every session reads from.

## Prerequisite
Before `/setup-planning`, have `CLAUDE_CODE_BEST_PRACTICES.md` in the repo root
(from the earlier research phase). The planning skills read from it.
