# One-off prompt: fold gap-analysis findings into the plan

This is NOT a skill — it's a one-time prompt with your specific decisions. Fill in
the bracketed lists, then paste it into Claude Code after reviewing GAP_ANALYSIS.md.

---

Read ARCHITECTURE_PLAN.md, GAP_ANALYSIS.md, decisions/ADR.md.

I'm accepting: [list findings]. I'm declining: [list] because [reasons].

Update ARCHITECTURE_PLAN.md to incorporate every accepted finding, add an ADR
entry per changed decision, note declined ones with my reasoning, then do a
consistency pass and flag anything the edits contradict. Summarize and stop.
