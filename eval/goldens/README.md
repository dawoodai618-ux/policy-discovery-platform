# Evaluation ground truth

The labelled set the **G3** release gate scores against (ADR-040, label source amended by
**ADR-060**). Three files, all referencing **ADR-010 anchors and never passage text** — that rule is
enforced by `goldens.assert_no_passage_text`, which runs before anything is written here.

| File | Contents |
|---|---|
| `queries.json` | query id, the question, predicate profile, kind, language, wave |
| `tier1_judgements.json` | `(query_id, anchor_id, parse_version, grade)` — retrieval relevance |
| `tier2_goldens.json` | `(query_id, expected_anchor_ids, should_abstain)` — generation |

## Where these labels come from

ADR-040 specified a recruited domain panel. That panel proved unrecruitable, so **ADR-060** moved
the label *source* — while keeping the property that mattered: judgements authored by
domain-competent **humans independent of the system under test**. AI-authored labels remain
forbidden; grading a model-bearing system against labels written by the same class of model measures
self-agreement, not correctness.

Current contents are converted from **QASPER** (Dasigi et al., AI2) — questions written by NLP
practitioners who saw only a paper's title and abstract, each answerable question carrying the
evidence paragraphs the answerer actually used, plus a block of questions marked *unanswerable*.

Current set: **948 queries · 1,787 judgements · 948 goldens · 60 no-answer cases**, satisfying both
the wave-1 (≥50 queries) and wave-2 (≥150 queries, ≥60 goldens, ≥15 no-answer) completeness gates.

## Reproducing this set

The goldens are committed; the text corpus they anchor into is not (it is large and rebuildable, so
it is gitignored). To rebuild both:

```bash
curl -L -o qasper.tgz https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz
tar -xzf qasper.tgz
uv run policy-eval-import-qasper qasper-dev-v0.3.json
uv run policy-eval-validate          # must report "submission is well-formed"
```

## Stated limitation — domain shift

QASPER is **NLP research papers, not policy grey literature**. These numbers validate the
*mechanism* — filtered hybrid retrieval, RRF fusion, cross-encoder rerank, closure construction,
L1/L2/L3 verification, abstention — under realistic long-document structure. They do **not**
establish policy-domain retrieval quality. That is what the locally-authored policy slice is for,
and it is why this limitation is recorded in ADR-060, here, and on the status page rather than
being quietly absorbed into a headline score.

## Attribution

QASPER is licensed **CC BY 4.0**. *A Dataset of Information-Seeking Questions and Answers Anchored
in Research Papers* — Pradeep Dasigi, Kyle Lo, Iz Beltagy, Arman Cohan, Noah A. Smith, Matt Gardner
(NAACL 2021), [arXiv:2105.03011](https://arxiv.org/abs/2105.03011).
Dataset: <https://allenai.org/data/qasper>.

Only derived **anchors, ids and grades** are redistributed here — no QASPER passage text is
committed to this repository.
