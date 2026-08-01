---
name: vertical-slice
description: >
  Implement Milestone 1, the thin end-to-end vertical slice: ingest one policy
  paper → embed → store → retrieve → grounded cited answer, using real components
  at trivial scale. Use when starting the first feature milestone.
---

# Milestone 1: end-to-end vertical slice

Read CLAUDE.md, IMPLEMENTATION_PLAN.md, ARCHITECTURE_PLAN.md, plan/decisions/ADR.md.

Goal: prove every architectural seam connects, on ONE paper. Use the REAL
embedding model, REAL vector store, REAL metadata store, REAL LLM call — trivial
scale, not stubbed. Integration, not features.

Build this spine only:
1. Ingest one PDF from a local folder; basic text extraction (no OCR yet).
2. Naive chunking (fixed-size or by-paragraph; not the final strategy).
3. Embed chunks with the real embedding model.
4. Store chunks + vectors in the real vector store; paper metadata in the real
   metadata store.
5. Retrieve: embed the query, similarity search, top-k chunks.
6. Answer: grounded prompt over retrieved chunks, returning an answer WITH a
   citation to the source paper/chunk.
7. Expose via ONE CLI command or ONE API endpoint.

OUT of scope (do not build): OCR, smart chunking, reranking, multi-tenancy, auth,
subscriptions, UI, batch ingestion, analytics.

Method: plan the files and show me before coding; write tests asserting retrieval
returns the relevant chunk and the answer contains a citation; implement; tests to
green; run lint. If anything contradicts the plan, stop and ask; record real
decisions in the ADR.

When done: update IMPLEMENTATION_PLAN.md, commit, summarize, and stop.
