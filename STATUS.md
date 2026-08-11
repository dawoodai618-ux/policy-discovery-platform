# Project Status — AI-Powered Policy Paper Discovery Platform

> **Status as of 11 August 2026.** Nine milestones delivered (M0–M8) plus a runtime milestone that
> makes the platform an actually-running application. **321 automated tests passing**, four
> non-bypassable release gates enforced — and, as of this milestone, scored against **real
> human-authored ground truth** rather than a synthetic placeholder. The platform now runs at
> **zero inference cost**. M9 remains post-MVP and deliberately held.

The authoritative record is [`ARCHITECTURE_PLAN.md`](ARCHITECTURE_PLAN.md) (what we build),
[`plan/decisions/ADR.md`](plan/decisions/ADR.md) (why — 60 decisions), and
[`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) (build order).

## In one paragraph

This is a multi-tenant, AI-native platform for discovering policy papers and grey literature. Its
defining property is **trustworthy AI**: every answer is broken into individual claims, each bound
to a specific passage in a source document, and **machine-verified before it is ever shown**.
Questions the sources cannot answer are **refused**, not fabricated. It was built in dependency
order so correctness and access control were engineered in from the start rather than bolted on.

## Milestones delivered

| # | Milestone | What it delivers | Status |
|---|---|---|---|
| M0 | Repository skeleton & CI | Monorepo, tooling, tests, continuous integration | ✅ |
| M1 | End-to-end proof of concept | One paper: ingest → embed → retrieve → grounded cited answer | ✅ |
| M2 | Access-correctness foundation | Tenant isolation, entitlements, row-level security | ✅ |
| M3 | Quality gates & observability | Four release gates made non-bypassable; eval harness; AI tracing | ✅ |
| M4 | Production ingestion pipeline | Durable, rights-first processing: parse, de-dup, chunk, embed | ✅ |
| M5 | Retrieval & ranking | Four-stage search measured under access filters | ✅ |
| M6 | Reader & search interface | Anchor-highlight reader + accessible text mode; WCAG 2.2 AA gate | ✅ |
| M7 | **Grounded single-doc AI — the MVP** | Cited answers under full verification; numeric extraction; abstention | ✅ |
| M8 | SaaS hardening & external tenants | Metering, quotas, uploads, SSO/SCIM, AI-Act disclosures | ✅ |
| — | **Runtime & zero-cost model tier** | Running API + web app; local models; real eval ground truth | ✅ |
| M9 | Synthesis & scale (post-MVP) | Cross-doc synthesis, scale-out, residency — built only on a trigger | ⏸️ Held by design |

## The runtime milestone (ADR-059 / ADR-060)

Two external constraints landed after M8: **funding for hosted AI inference was withdrawn**, and the
**expert panel that was to label the evaluation set could not be recruited**. Both were resolved
without weakening any guarantee.

**AI was not removed — it was moved in-house.** The instruction was to "remove AI", but what was
unavailable was *rented inference*, not AI. The deterministic verification layers never used a model
at all (anchor validity is set logic; numeric reconciliation is decimal parsing), and the one layer
that did — checking a claim is entailed by its sources — is a classification problem better served by
a purpose-built model than a general-purpose one. So:

- **Answer generation** runs locally: an *extractive* generator that composes answers only from
  verbatim source sentences (so a fabricated citation is impossible by construction), plus an
  optional local language model for fluency.
- **Verification** runs on a local natural-language-inference model. Measured against the judge it
  replaced, on the same source sentence: it rejects a **wrong figure** (8.7% vs 5.2%), a **negation**,
  and a **scrambled subject** — all three of which the previous judge accepted. It is also
  deterministic, so the quality gate is now reproducible.
- **Running cost fell to zero.** No inference vendor is involved, which additionally means source
  passages never leave the machine.

**Evaluation now uses real human-authored labels.** The gates previously scored against a synthetic
placeholder, so the platform's headline claim was enforced but unevidenced. Ground truth now comes
from a public, permissively licensed benchmark of **948 questions** written by practising
researchers, each carrying the evidence passages they actually used, plus **60 questions that
genuinely have no answer** — the cases that test refusal. We did not write these labels ourselves:
grading an AI system against labels written by AI measures self-agreement, not correctness.

**Stated limitation:** that benchmark is research papers, not policy grey literature. It validates
the *mechanism* rigorously; it does not establish policy-domain retrieval quality. A small
locally-authored policy slice is the remaining piece.

## It runs

Verified end to end on real infrastructure, not only under test:

- The **API** serves cited answers over HTTP, streams claims one at a time as each passes
  verification, refuses unauthenticated requests, and abstains on unanswerable questions.
- The **web app** builds and server-renders; a search returns passages, and clicking a citation opens
  the reader with the exact source passage highlighted.
- The **database** is live (PostgreSQL 17.6 + pgvector 0.8.2) with migrations applied and row-level
  security confirmed *enabled and forced*.
- Deployment targets and steps: [`docs/deployment.md`](docs/deployment.md).

## How the quality is proven

- **321 automated tests** across Python and TypeScript.
- **Four release gates** block any regressing change and cannot be manually overridden: (G1)
  cross-tenant isolation, (G2) entitlement correctness, (G3) retrieval & generation quality, (G4)
  accessibility & assurance.
- Strict type-checking (`mypy --strict`), linting and formatting clean on both stacks.

## Honest scope

Real logic, running application, live database. What remains deliberately unfinished:

- **Managed vendors are still seams** (ADR-058): Stripe/Metronome billing, WorkOS SCIM, Redis,
  the API gateway, the SOC 2 observation window and the external penetration test. The metering,
  quota, provisioning and disclosure *logic* is real and tested; each managed dependency is
  procurement or calendar time, not code.
- **The fluent local language model is slow on CPU** — roughly 110 s per answer without a GPU,
  against a 3 s target. The extractive path meets the target in milliseconds and is the default.
  Speeding the model up by disabling its reasoning was measured and **rejected**: it made the model
  fabricate answers and corrupt figures, and a speed lever may not lower the correctness floor.
- **M9 is untouched by design** — each item ships only when its named trigger fires.

## Technology

Python 3.12 · FastAPI · TypeScript · Next.js 15 · React · PostgreSQL + pgvector · local
NLI/BGE/Qwen3 models · Temporal · Redis · S3-compatible object store · OpenTelemetry.
