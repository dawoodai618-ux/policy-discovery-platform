---
name: setup-planning
description: >
  Set up the multi-session, phased architecture-planning workflow for the
  AI-powered policy-paper database. Creates the /plan scaffolding and phase plan.
  Use once at the very start of planning.
---

# Set up phased architecture planning

We are producing an implementation-ready architecture plan for the project below.
This spans MULTIPLE sessions. Sessions don't share memory, so use markdown files
on disk as shared memory. Each phase builds on prior phases so the result is one
coherent plan. Read CLAUDE_CODE_BEST_PRACTICES.md and follow it throughout.

## Project context
A modern, world-class, AI-powered database and discovery platform for policy papers.
- Primary purpose: accelerate research at WIT, LUMS (Lahore University of
  Management Sciences).
- Commercial model: subscription access for external research institutions, think
  tanks, government agencies, and other universities.
- Target capabilities (refine in Phase 1): full-text + semantic search; RAG Q&A /
  chat with accurate citations; summarization, key-point extraction, topic/entity
  tagging; ingestion pipeline for PDFs/scanned docs with OCR + metadata extraction;
  multi-tenant subscription access control; usage analytics.
- Open questions to resolve with me, not guess: corpus size; budget; cloud vs
  on-prem vs hybrid; data-residency/compliance (esp. government/institutional
  data); whether papers are public, licensed, or LUMS-internal.

## Step 1 — Scaffolding (don't research yet)
Create /plan with:
- 00_PROGRESS.md — phase tracker with status + handoff notes per phase.
- 00_PLAN_OF_PHASES.md — the phase breakdown below (goal, key questions,
  dependencies, output file each).
- 00_PROJECT_BRIEF.md — copy the Project context above into here.
- decisions/ADR.md — decision log: decision, options considered, why this won,
  dependencies.

## Step 2 — Phase plan (adjust if best-practices file suggests better)
- P1 Requirements, users, constraints, landscape → plan/01_requirements.md
- P2 Data: ingestion, storage, data model, embeddings/vector store → plan/02_data.md (needs P1)
- P3 AI/ML: search, RAG, summarization, tagging, quality/hallucination controls → plan/03_ai.md (needs P1,P2)
- P4 Application: APIs, frontend, multi-tenancy, auth, subscriptions, security → plan/04_application.md (needs P1-P3)
- P5 Infra: deployment, scalability, tech-stack, cost, roadmap, risks → plan/05_infra_and_stack.md (needs P1-P4)
- P6 Coherency review + consolidated ARCHITECTURE_PLAN.md

## Step 3 — Mandatory method for EVERY phase
1. Re-read 00_PROGRESS.md, 00_PROJECT_BRIEF.md, plan of phases, ADR log, and all
   prior phase outputs — continue from real prior work, not memory.
2. Research thoroughly with cited sources.
3. Self-interrogate: write the hard questions this phase must answer, answer each
   arguing at least two options and picking the best with explicit reasoning.
   Surface non-obvious questions ("what at 10x corpus?", "how to prevent citing
   the wrong document?", "how to isolate one subscriber's data?"). Refine until
   internally consistent and consistent with earlier phases.
4. Record decisions in decisions/ADR.md.
5. Write the phase output file: clear, digestible, Mermaid diagrams.
6. Update 00_PROGRESS.md: mark complete + handoff notes.
7. STOP, summarize decisions and open questions for me, and say what to run next.
   Don't roll into the next phase.

Now do Step 1 and Step 2 only, then show me the phase plan and stop.
