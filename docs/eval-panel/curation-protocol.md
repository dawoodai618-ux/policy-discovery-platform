# Eval Domain Panel — Curation & Labelling Protocol

> **Purpose.** This is the turnkey kit for recruiting and running the domain panel that
> produces the labelled evaluation set (open question **#10**, ADR-040). That set is the
> ground truth behind the **G3** release gate: today G3 Tier-1 (M5) and Tier-2 (M7) are
> *enforcing* but score against a **synthetic placeholder** baseline. When this panel's two
> waves land, the gate wiring does not change — only the numbers become real.
>
> **Why this is on the critical path.** M9 item 1 (cross-document synthesis) is promoted only
> when its trigger — *"internal single-doc quality bars met"* — fires, and those bars cannot be
> credibly measured until the labelled set replaces the placeholder. Recruiting this panel is
> therefore the single highest-leverage thing that moves M9 forward. Everything engineering can
> do to make it turnkey is done (registry schema, one-command validator); the remaining work is
> **human and cannot be faked** — engineering never writes a label (ADR-040).

---

## 1. The panel

| Role | Count | Time | Responsibility |
|---|---|---|---|
| Practising policy researchers | 2–3 | ~6 h each | Author queries; grade retrieval relevance; author golden answers |
| Librarian / information specialist | 1 | ~6 h | Coordinate, adjudicate disagreements, own the taxonomy/provenance view |

Recruit from the WIT/LUMS researcher community first (internal-first, per ADR-034). The panel
works **against the shipped reader** (M6): they read documents, and cite passages by
**clicking** them, so an anchor id is captured for them — they never type an anchor by hand.

## 2. The one non-negotiable rule — anchors, never passage text (ADR-040)

Every relevance judgement and every golden answer references a passage **only** by its anchor
id and `parse_version`. **No passage text is ever copied into a label file.** That is what
lets the labelled set live in the repo and run in CI with no redistribution problem. The
validator enforces it; a forbidden text key is a release blocker, not a note.

The **query text** is the exception and lives in `queries.json` — a query is the user's own
question, not content drawn from a licensed document.

Anchor id grammar (produced by the reader; you copy, never compose it):

```
<manifestation_id>:v<parse_version>:p<page>:<char_start>-<char_end>
<manifestation_id>:v<parse_version>:p<page>:<char_start>-<char_end>:t<table>:r<row>:c<col>   # a table cell
```

## 3. The two waves

| Wave | Gates | Deliverable |
|---|---|---|
| **Wave 1** | M5 Tier-1 (retrieval) | **50 queries**, each with graded relevance judgements over the retrieved candidates |
| **Wave 2** | M7 Tier-2 (generation) | **150 queries** total + **60 golden answers**, including **≥15 deliberate no-answer cases** |

Deliver wave 1 before the M5 embedding/reranker bake-off (it has no baseline without it) and
wave 2 + goldens before the M7 Tier-2 gate can measure faithfulness/abstention for real.

### Query mix (author for coverage, not convenience)
- Span the two-level taxonomy spine (ADR-042) and the predicate profiles — include queries
  that are answerable under `read` but must be **refused** under `ai_generate`.
- Include **numeric** queries (a specific figure with a unit/period/basis) — these feed the
  M7 L3 exact-match slice.
- Include **summary** queries and **factual** lookups.
- Include the **no-answer** cases: questions the corpus genuinely cannot answer. The correct
  behaviour is abstention; these guard against fabrication and are worth their weight.

## 4. The grading scale (Tier-1)

| Grade | Meaning |
|---|---|
| `3` | Directly answers the query |
| `2` | Relevant — materially helps answer it |
| `1` | Marginal — tangentially related |
| `0` | Not relevant |

Grade every candidate the retriever surfaces for a query, plus any passage a researcher knows
*should* have been retrieved (a recall probe). Two researchers grade each query independently;
the librarian adjudicates disagreements ≥2 grades apart. Record inter-annotator agreement
(Cohen's κ target ≥ 0.6) alongside the deliverable.

## 5. Golden answers (Tier-2)

For each wave-2 query, record:
- `expected_anchor_ids` — the anchors a **correct** answer must rest on (an answerable query
  needs ≥1; a no-answer query has **none**).
- `should_abstain` — `true` iff the corpus cannot answer it. A query tagged `kind: no_answer`
  in the registry **must** have `should_abstain: true`, and vice versa.

Golden answers assert *which passages a faithful answer cites*, not the prose — the L2 judge
scores faithfulness against these anchors, so no answer text is stored.

## 6. File format & submission

Author three files in `eval/goldens/` (the placeholder versions show the exact shape):

- **`queries.json`** — one object per query: `query_id`, `query`, `predicate_profile`
  (`search`|`read`|`ai_generate`|`extract`), `kind` (`factual`|`numeric`|`summary`|`no_answer`),
  `language`, `wave` (1|2), optional `notes`.
- **`tier1_judgements.json`** — one object per judged passage: `query_id`, `anchor_id`,
  `parse_version`, `grade`.
- **`tier2_goldens.json`** — one object per wave-2 query: `query_id`, `expected_anchor_ids`,
  `should_abstain`.

`query_id` is a stable kebab-case slug (e.g. `q-fiscal-deficit-2023`) and is the join key
across all three files.

### Validate before you hand off

```bash
uv run policy-eval-validate
```

This checks — and reports every concrete failure — that:
- query ids are unique; every judgement/golden resolves to a registered query;
- profiles, kinds, languages and waves are valid;
- grades are in `{0,1,2,3}`;
- every anchor id is well-formed and its embedded `v<n>` matches the row's `parse_version`
  (a mismatch is a stale label pinned to a superseded parse generation — ADR-036);
- abstention is consistent: a no-answer query abstains with no anchors; an answerable query
  has ≥1 anchor.

For a wave-completeness check (sizes + the no-answer quota) call `validate_wave` from
`policy_eval.curation`:

```python
from policy_eval.curation import load_queries, validate_wave
from policy_eval.goldens import load_tier1_judgements, load_tier2_goldens

# Wave 1: 50 queries
validate_wave(load_queries(), load_tier1_judgements(), load_tier2_goldens(), wave=1, min_queries=50)
# Wave 2: 150 queries, 60 goldens, >=15 no-answer
validate_wave(
    load_queries(),
    load_tier1_judgements(),
    load_tier2_goldens(),
    wave=2,
    min_queries=150,
    min_goldens=60,
    min_no_answer=15,
)
```

## 7. What happens when the set lands

1. The three files replace the placeholders wholesale, pinned to the real corpus'
   `manifestation_id` and `parse_version`.
2. `policy-eval-validate` (and the wave checks) go green in CI.
3. The M5 bake-off runs on the real wave-1 queries; the winning embedding/reranker/contextual
   arm is chosen on evidence (ADR-014), not asserted.
4. The G3 Tier-1 and Tier-2 baselines are set from the real numbers — the gate that has been
   *enforcing against a synthetic baseline* now enforces against ground truth.
5. With the single-doc quality bars measured, the M9 item-1 trigger can be evaluated on real
   evidence.

---

*Engineering owns the tooling in this document and the `policy_eval.curation` validator.
The panel owns every label. The two never cross (ADR-040).*
