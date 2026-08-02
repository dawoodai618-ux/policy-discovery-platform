# Golden files — the labelled eval corpus (ADR-040)

These files are the **mechanism**, not the real corpus. The real labelled set is built by a
domain panel of 2–3 practising policy researchers coordinated by the librarian persona;
**engineering builds the tooling and never writes a label** (ADR-040). It arrives in two
waves — wave 1 (50 queries) unblocks the M5 embedding bake-off, wave 2 (+100) stabilises the
M5 Tier-1 gate, and 60 golden answers (incl. ~15 no-answer cases) gate M7 Tier-2.

What ships here now is a tiny placeholder that exercises the harness end-to-end in CI.

## The one non-negotiable rule: anchors, never text

Every judgement and golden references a passage **only** by its ADR-010 `anchor_id` and
ADR-036 `parse_version`. **No passage text is ever copied into these files** — that is what
lets the set live in-repo and run in CI with no redistribution problem, and it is enforced
by `assert_no_passage_text` in `policy_eval.goldens` (a forbidden text key is a release
blocker). Anchor ids look like `man-<hash>:v<parse_version>:p<page>:<start>-<end>`.

## Files

- **`queries.json`** — the **query registry**: `(query_id, query, predicate_profile, kind,
  language, wave, notes?)`. This is the *one* file that carries **query text** — the user's
  own question, which is **not** passage text, so it lives in-repo legitimately. The
  anchor-only rule above governs the judgement/golden files, not this one. `predicate_profile`
  ∈ {`search`,`read`,`ai_generate`,`extract`}; `kind` ∈ {`factual`,`numeric`,`summary`,
  `no_answer`}; `wave` ∈ {1,2}.
- **`tier1_judgements.json`** — graded relevance labels `(query_id, anchor_id,
  parse_version, grade)`. Grades are the ADR-040 scale: `0` not relevant · `1` marginal ·
  `2` relevant · `3` directly answers. Scored by nDCG@k / MRR / recall@k.
- **`tier2_goldens.json`** — per-query `(expected_anchor_ids, should_abstain)`. The
  `should_abstain: true` row is a deliberate no-answer case (abstention correctness).

The anchors above are illustrative and pinned to a fictional `man-sample01` parse
generation; they are replaced wholesale when the real corpus and its `parse_version` land.

## Validating a submission

The panel's deliverable is ingested and checked in **one command** — engineering never
writes a label, but it does check the submission is *well-formed* (referential integrity,
the anchor grammar, parse-version pinning, and ADR-040 abstention consistency):

```bash
uv run policy-eval-validate      # validates queries.json + the two golden files in-repo
```

The logic lives in `policy_eval.curation` (`validate_submission` / `validate_wave`); the
wave gates are **wave 1** = 50 retrieval-judged queries, **wave 2** = 150 queries + 60
golden answers incl. ≥15 no-answer cases. See
[`docs/eval-panel/curation-protocol.md`](../../docs/eval-panel/curation-protocol.md) for the
full authoring + submission kit the panel follows.
