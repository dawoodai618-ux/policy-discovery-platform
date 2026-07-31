# Gap Analysis — stress-testing ARCHITECTURE_PLAN.md against 2025–26 state of the art

> **Status:** **The five Critical findings were approved and folded in on 2026-07-21** as ADR-047…051,
> with the corresponding edits to `ARCHITECTURE_PLAN.md` (§1–§16, including the new Chain E and a fourth
> release gate). **The Important and Nice-to-have findings were reviewed and deliberately not decided** —
> §4 and §5 are the live backlog, and this document is their record.
> **Date:** 2026-07-21 · **Scope:** `ARCHITECTURE_PLAN.md` + `plan/decisions/ADR.md` (ADR-001…046), read in full.
> **Posture:** adversarial. The plan is strong; this document deliberately looks only for where it falls short.

| Finding | Disposition |
|---|---|
| **C1** Streaming contradicts the grounding gate | ✅ **Folded in** — ADR-047; §2.3, §4.2, §6.1, §7.4, §7.5, §8.3, §9, §11 |
| **C2** Answer cache has no predicates | ✅ **Folded in** — ADR-048; §3, §4.1, §4.5, §7.1, §8.3, §9, R14 |
| **C3** No compliance / accessibility posture | ✅ **Folded in** — ADR-049; §1, §2.3, §7.5, §8.3, §9 (4th gate), §11, R16 |
| **C4** Filtered recall assumed, not measured | ✅ **Folded in** — ADR-050; §2.3, §4.1, §6.1, §8.3, §9, §11, R15 |
| **C5** No contextual retrieval | ✅ **Folded in** — ADR-051; §3, §5.3, §5.4, §6.2, §10.1, §11 |
| **I1–I14, N1–N8** | 🔶 **Open backlog** — reviewed, evidenced, undecided. §16.2 of the plan surfaces the four most consequential |

---

## 1. Headline

**The plan is well above average and its two core mechanisms — the entitlements/isolation chain and the
L1/L2/L3 grounding gate — are genuinely differentiated.** The coherency review that produced ADR-035…039
was real work and caught real seams.

But it was a review of **internal consistency**, not of **external state of the art**, and that shows.
The findings below cluster into four kinds:

1. **One outright contradiction** the coherency review missed because it traced Chain B (grounding) and
   ADR-024 (delivery) separately and never against each other — you cannot stream token-by-token *and*
   gate the complete output. (C1)
2. **Two stores/paths that sit outside the guarantees the plan believes are total** — the answer cache
   is a fourth retrieval store with no predicates (C2), and the observability layer exports the very
   content the rights model exists to contain (I7).
3. **Assumptions that were true in 2024 and are not true now** — VLM parsing economics (I6), pgvector's
   filtered-search behaviour (C4), and the ranking stack's ceiling without contextual retrieval (C5).
4. **A whole category the plan simply does not contain**: everything between "engineering is correct"
   and "a university or government agency can actually buy this" — compliance, accessibility conformance,
   metadata quality, and the export/citation workflow that terminates the plan's own job map. (C3, I4, I11)

**The single most consequential omission is not technical.** The plan is engineered to a standard that
will pass a technical review and fail a procurement review. C3 is the finding most likely to cost real
money.

---

## 2. Scorecard

| Area | World-class bar | Plan status | Finding |
|---|---|---|---|
| Verifiable citation / grounding | Machine-checked claim→span attribution, abstain on failure | **Exceeds bar** — L1+L2+L3 with regenerate-then-abstain is stronger than any shipping competitor | — |
| Delivery of grounded answers | Verified content only, streamed incrementally | **Gap — contradiction** | **C1** |
| Tenant isolation (stores) | Predicates + RLS + partition + cell | **Meets bar** for the stores it names | — |
| Tenant isolation (cache) | Cache key includes entitlement context | **Missing** | **C2** |
| Filtered vector recall | Measured recall *under predicate* at realistic selectivity | **Missing** — assumed, never measured | **C4** |
| First-stage retrieval quality | Hybrid + RRF + **contextual chunk augmentation** | **Partial** — hybrid/RRF present, contextual retrieval absent | **C5** |
| Reranking | Cross-encoder, with latency co-gated | **Partial** — quality-gated only; latency budget doesn't survive contact | **I1** |
| Query understanding | Rewrite, expansion, acronym/entity, cross-lingual | **Gap** — "optional rewrite", no detail, no cross-lingual story | **I12** |
| Offline eval | Graded, pooled, anchor-referenced, versioned | **Exceeds bar** — ADR-040 is unusually good | — |
| Online eval / feedback flywheel | Explicit + implicit signals feeding the golden set | **Missing** | **I2** |
| Experimentation | A/B or interleaving on ranking changes | **Missing** | **I3** |
| Compliance & procurement | SOC 2 II, VPAT/ACR, DPA, subprocessors, retention | **Missing entirely** | **C3** |
| Accessibility | WCAG 2.2 AA + published ACR | **Gap** — "WCAG-aware" is not a conformance claim | **C3** |
| Ingestion / OCR | Benchmarked tier choice, VLM as a real option | **Partial** — right shape, 2024 cost premise | **I6** |
| Metadata quality | GROBID/ROR/Crossref identifier resolution | **Missing** | **I4** |
| Corpus provenance / link rot | Capture datetime, re-crawl, resolvable permalink | **Missing** — named as a problem, never solved | **I5** |
| Dedup quality | Measured, precision-weighted | **Gap** — HITL queue, no metric | **I9** |
| Observability privacy | Traces inside the trust boundary | **Gap** | **I7** |
| Cost levers | Routing, caching, batch, **effort**, platform-aware | **Partial** — `effort` absent; Bedrock lever loss unmodelled | **I10** |
| Research workflow (export/cite/collect) | RIS/BibTeX/CSL, collections, MCP | **Missing** | **I11** |
| Adversarial corpus / RAG poisoning | Faithfulness ≠ truth; source trust tier | **Gap** | **I13** |

---

## 3. Critical findings

### C1 — Streaming and the grounding gate contradict each other

**The gap.** §7.4 commits to *"**SSE** streams AI answers token-by-token with inline citation anchors,
hitting the <3s first-token target"*. §4.2, §6.1 and §9 commit to *"nothing reaches a user without
passing L1 and L2"* and *"the generation path is gated"*. These cannot both be true. L2 entailment runs
**per decomposed claim** over a *completed* structured output (ADR-015/043); L3 re-reads the source span
(ADR-046). Token-by-token streaming necessarily puts unverified text on screen. The only two ways to
honour both as written are to (a) show claims and retract failures — which is strictly worse than never
showing them, because a wrong citation has already been read — or (b) buffer the whole answer, which
blows the <3s target since the clock would then include retrieval + rerank + generation + N judge calls.

The coherency review verified Chain B link-by-link and verified ADR-024's interaction styles, but never
traced the chain **through** the transport. It is the same class of seam as ADR-035 (two ADRs each
assuming the other owned a rule) and it is arguably sharper, because it is visible to the user.

**Measured against.** Streaming moderation is a solved shape in current practice: SentGuard evaluates a
*sentence-shifted* prefix while the model decodes the next sentence and the front end renders only
already-verified chunks; NVIDIA NeMo Guardrails and Guardrails AI both ship streaming validation that
decouples generation from display for exactly this reason.

**Recommended change — new ADR: verify-then-emit at claim granularity.**
- Generation emits **structured claims incrementally** (streamed tool-call/JSON; `strict: true` on the
  claim schema, `eager_input_streaming` on the tool so partial claim objects arrive as they form).
- Each **completed** claim enters L1 → (L2 | L3) while the model generates the next. Verification is
  pipelined against generation, not serialised after it.
- The reader renders **only verified claims**. A claim never appears and then disappears.
- The pre-first-claim window is filled with **real progressive disclosure**, not a spinner: retrieved
  sources appear as soon as retrieval resolves, which is honest, useful, and independently valuable.
- **Restate the SLO in terms the architecture can actually hold**:
  `time-to-first-source < 1s` · `time-to-first-verified-claim < 3s` · `answer-complete P95` tracked separately.
- The regenerate-once path (ADR-015) gets its own stated latency allowance, because it is a second
  round trip on the user's clock and is currently unbudgeted anywhere.

---

### C2 — The answer cache is a fourth retrieval store with no predicates on it

**The gap.** §8.3 holds the P95 target partly with *"Redis-cached hot answers/entitlements"*, and ADR-030
repeats it. Now read Chain A (§4.1): it enumerates the lexical index, the vector index, Postgres+RLS, and
the SoR re-check. **The cache appears in no diagram, no predicate profile, no leak-test description, and
no ADR.** ADR-012's entire argument is that controlling fields must travel *with the data* into every
store outside the transactional SoR, "so those stores cannot return forbidden passages even if
application code forgets a filter." The cache is precisely such a store, and it is the one place the rule
was not applied.

A hot-answer cache keyed on query text (or query embedding) returns tenant A's grounded answer — built
from tenant A's private uploads or from licensed full text tenant B cannot see — to tenant B. This is not
a subtle failure mode; it is the plan's own R1, arriving through the performance optimisation.

**Measured against.** OWASP's 2025 LLM Top 10 added **LLM08:2025 Vector and Embedding Weaknesses**
specifically because permissions do not transfer through embedding and retrieval pipelines and vector
stores cannot enforce a source system's original permissions. Published multi-tenant RAG work reports
KV-cache timing and **semantic caching as cross-tenant side channels**, and one four-tenant study found
benign (non-adversarial) queries triggering cross-tenant leakage at very high rates purely through
organic entity overlap — i.e. you do not need an attacker for this to fire.

**Recommended change — new ADR: every cache entry is entitlement-bearing.**
- Cache key = `hash(normalised_query, billing_tenant_id, resolved predicate profile, index_version, parse_version, model_version)`.
  Never the query alone. Never "tenant_id" alone — the *profile*, because two users in one tenant on
  different plans have different entitlements (ADR-038's whole point).
- **Semantic / embedding-similarity answer caching is forbidden across tenant boundaries**, full stop.
  Near-miss matching is exactly the mechanism that defeats key-based isolation.
- A cache entry stores the **anchor set** it was built from, so the ADR-039 rights-revocation priority
  lane can invalidate it by document — otherwise revocation propagates to the indexes and not to the
  answers already computed from them.
- ADR-031's cross-tenant leak suite gains: cache-key collision, cache-poisoning, and
  revocation-invalidates-cache cases. These also become production canaries per ADR-033.

---

### C3 — There is no compliance, assurance or accessibility posture, and that gates revenue

**The gap.** The plan sells to **universities and government agencies**. It contains: no SOC 2, no
ISO 27001, no VPAT/ACR, no DPA or subprocessor register, no documented no-training-on-customer-data
commitment, no data-retention/deletion policy beyond per-tenant hard delete, no DPIA support, no
FedRAMP decision, no status page or SLA. B4 offers *"first external pen-test"* — that is one line item
out of a security questionnaire that will run to hundreds.

§7.5 says the UI is *"accessible (WCAG-aware)"*. "WCAG-aware" is not a conformance claim, and no
procurement office accepts it.

This is not a security nit. It is the difference between "we built it" and "they can buy it."

**Measured against.**
- SOC 2 Type II is now a **baseline for enterprise SaaS contract qualification**, not a differentiator;
  it is also the recognised foundation for FedRAMP, with roughly 35–55 additional FedRAMP-specific
  controls layered on top.
- FedRAMP authorisation is **mandatory** for cloud services processing US federal agency data. If "government
  agencies" includes US federal, that is a multi-year, multi-million-dollar programme and needs to be an
  explicit in/out decision now, not a discovery in B4.
- **ADA Title II required WCAG 2.1 AA for large public entities by 24 April 2026 — that deadline has
  already passed as of today.** Public universities are covered, explicitly *including third-party vendor
  tools*. Procurement now routinely disqualifies bids that arrive without a completed VPAT/ACR, before
  technical review begins.
- **EU AI Act transparency and high-risk obligations apply from 2 August 2026 — twelve days from now.**
  At minimum Article 50 requires users be told they are interacting with an AI system and that generated
  content be marked machine-readably. The plan generates cited text and exportable spreadsheets and says
  nothing about either.

**Why this is architecture, not paperwork.** Two of these have real design consequences that get 10×
more expensive if deferred:

1. **Accessibility.** The differentiator is a PDF.js reader with a coordinate-overlay highlight
   (ADR-025/029). That is the single hardest accessibility surface in the product, and scanned PDFs are
   inherently inaccessible to screen readers. A conformant **accessible text-mode reading path** —
   reflowed, semantically structured, with anchors expressed as ARIA-navigable landmarks rather than
   pixel boxes — has to be designed alongside the visual reader, not retrofitted. The plan's own
   generational anchors and structured passages make this achievable; nothing else in the design does.
2. **Evidence collection.** SOC 2 evidence is nearly free if the audit log, change management and access
   reviews are designed for it in B0, and painful if reconstructed later. The plan already has
   tenant-aware audit logging (ADR-026), non-bypassable gates (ADR-031) and IaC-provisioned environments
   (ADR-031) — the controls largely exist and are simply not mapped to a framework.

**Recommended change — new ADR: compliance & assurance track, started in B0.**
- **B0:** control mapping (existing gates/audit/IaC → SOC 2 TSC), subprocessor register naming
  Anthropic, the embedding/reranker vendor, the identity vendor and the observability vendor; DPA
  template; retention & deletion policy; documented no-training commitment (Anthropic zero-data-retention
  is a configuration, not a negotiation — note the interaction: **Claude Fable 5 requires 30-day
  retention and is unavailable under ZDR**, so a ZDR commitment constrains model choice).
- **B2 (not B4):** VPAT/ACR against **WCAG 2.2 AA**, with the accessible reading path shipped as part of
  the reader, not after it.
- **B4:** SOC 2 Type II observation window complete; pen-test; EU AI Act Article 50 disclosures live.
- **Explicit decision** on FedRAMP/StateRAMP — recommended: *out of scope until a named US-federal
  tenant trigger*, recorded as a decision so it stops being an unexamined assumption.

---

### C4 — pgvector's filtered search is not the unconditional advantage ADR-008 rests on

**The gap.** Three ADRs load-bear on one sentence: *"pgvector's single-SQL join of vector similarity +
relational filters is the decisive advantage"* (ADR-008), *"predicates apply **before** fusion — we never
rank content the user cannot see"* (ADR-013/§4.1), and the rejection of dedicated vector stores because
they *"push filtering to an app-layer fan-out."*

In practice, pgvector's HNSW filtering is not a true pre-filter. Metadata filtering is applied **against
the candidate set the index returns**, not inside the graph traversal. The consequence is the classic
filtered-ANN failure: when the predicate is highly selective, the `ef_search` candidates come back and
*then* get filtered, so you are left with a small, biased fraction of the intended top-k — **recall
degrades silently rather than erroring.** Highly selective predicates are not an edge case here; they are
the *normal* case. A tenant entitled to a small slice of a large shared corpus, or the `ai_generate`
profile filtering to `may_generate_ai_derivative = true`, is exactly the low-selectivity condition.

Nothing in the plan measures this. ADR-019's Tier-1 evals measure nDCG/MRR/recall — presumably unfiltered,
since no predicate profile is mentioned in the eval design. So the system could pass its retrieval gate
comfortably and still return degraded results to every entitlement-constrained user in production.

**Measured against.** Current pgvector-vs-Qdrant production comparisons note explicitly that pgvector's
metadata filtering happens as a post-filter on the candidate set rather than inside the HNSW graph, which
is the material behavioural difference from dedicated stores. The plan's ~50–100M migration trigger is
otherwise **well calibrated** and matches current guidance — pgvector/pgvectorscale is credible to that
range and pgvectorscale's DiskANN variant degrades more gracefully than the plan gives it credit for.
The trigger is right; the *filtering premise* is what is over-stated.

**Recommended change — amend ADR-008/013 and ADR-019:**
1. Require **pgvector ≥ 0.8 iterative index scans** with a tuned `max_scan_tuples`, which is the
   mechanism that actually recovers recall under filter — and state it as a requirement, since it is
   off by default.
2. Make the common predicates **index selection rather than post-filtering**: partial indexes and/or
   native partitioning keyed on `tenant_scope` and `visibility`. This composes with ADR-020's existing
   partitioning of private data — it extends the same idea to the shared corpus's dominant filters.
3. **New mandatory Tier-1 eval slice: recall@k under each predicate profile at realistic selectivity**
   (including a deliberately harsh ~1–2% selectivity case). This is the metric that would have caught it.
4. **New named trigger for the Qdrant migration**, independent of vector count: *filtered recall below
   baseline at measured selectivity*. Today the only trigger is scale, which means the system can be
   quietly broken at 5M vectors and nothing fires.
5. Correct the ADR-008 rationale text: pgvector's advantage is **transactional consistency between rights
   and vectors**, which is real and valuable. It is not "filtering is free." Keeping the honest version
   protects the decision when someone re-examines it.

---

### C5 — The retrieval stack omits the technique with the largest published gain for exactly this corpus

**The gap.** The ranking pipeline — BM25 + dense → RRF(k≈60) → cross-encoder → parent expansion — is
correct, well-argued, and **standard practice as of about 2024**. It is now the floor, not the ceiling.
The single largest missing piece is **contextual retrieval**: using a cheap model to prepend
chunk-specific situating context to each chunk *before* embedding **and before BM25 indexing**.

Anthropic's published measurements: contextual embeddings alone cut top-20 retrieval failure by **35%**
(5.7% → 3.7%); contextual embeddings **+ contextual BM25** cut it by **49%** (5.7% → 2.9%); with
reranking on top, **67%**.

This matters more for grey literature than for almost any other corpus, and for the same reason ADR-045
gives for tables. A chunk reading *"the deficit rose to 5.2% in the following year"* carries no
indication of which country, which fiscal definition, which report, or which year "following" refers to.
The plan's parent expansion restores that context **for generation** — but retrieval still matches
against the naked child chunk. Contextual retrieval fixes the half ADR-013 leaves open.

It is also unusually cheap *here*: the context-generation pass is a per-chunk call over a document
already in the prompt cache, run as a Batch API job — both levers ADR-032 has already committed to. The
plan has pre-built the cost mitigation for a technique it does not use.

**Recommended change — new ADR: contextual chunk augmentation as a B1 ingestion stage.**
- New staged, content-hash-keyed artifact between chunk and embed. Fits ADR-009/037 with **zero**
  structural change: a context regeneration re-runs `context → embed → index` only; parse cost is
  untouched.
- Indexed and embedded in both the lexical and vector stores. **Not citable** — anchors continue to
  resolve to the original span, so ADR-035's closure rule and ADR-036's generations are unaffected. This
  is the one integration detail that must be explicit or it will be got wrong.
- Enters ADR-019 as a **bake-off arm**, not an assertion — measured on the ADR-040 set, with the
  entity/acronym-heavy 15% slice as the primary readout since that is where it should pay most.
- Cost: prompt-cached + batched, on the Haiku tier. Bounded and one-time per parse generation.

*(Ranked last among the Criticals: it is a quality-ceiling issue, not a correctness or revenue one. But
in a product whose entire thesis is retrieval quality over a messy corpus, shipping without it is
shipping at a ceiling a competitor can measurably beat.)*

---

## 4. Important findings

### I1 — The P95 < 1s budget is already spent by the reranker
Hosted cross-encoders measure **~595–603 ms round-trip** (Cohere Rerank 3.5; Voyage rerank-2.5
comparable), and API reranking commonly adds 100–400 ms to p50 with spikes under load. Add entitlement
resolution, two parallel retrievals, RRF, parent expansion, the ADR-039 SoR re-check and BFF hops, and
the 1s budget is gone *before generation starts*. The plan's mitigation — "rerank on for AI answers,
skippable for facet browsing" — protects the path that didn't need protecting.
**Fix:** split the SLO per path (browse P95 <1s un-reranked · search-with-rerank P95 <1.5s · AI
first-verified-claim <3s with a declared retrieval sub-budget ≤700 ms). Add **sub-200 ms reranker
candidates** (Jina Reranker v3 ~188 ms; BGE-reranker-v2-m3 self-hosted on the ADR-028 GPU pool) as
first-class bake-off arms — the "residency fallback" reranker may deserve to be the default. Make
**latency a co-equal ADR-019 gate criterion**: a reranker that wins nDCG and misses the budget is not
shippable, and today nothing says so.

### I2 — No feedback loop: the eval set can only decay, never grow
ADR-040 is excellent and static. There is no thumbs up/down, no per-claim "this citation doesn't support
this", no citation click-through capture, no reformulation or abandonment signal, and no path from a
production failure into the golden set. R10 mitigates rot by *re-auditing what exists*, which cannot
discover what is missing. Current practice treats production traces as the primary source of eval growth,
with implicit signals (copy/export = positive; immediate rephrase = negative; abandonment = negative) as
the dense complement to sparse explicit feedback.
This is also the **only** mechanism that produces the abstention-correctness data ADR-043 requires in
order to ever relax the threshold — as written, ADR-043's revisit trigger can never fire.
**Fix:** extend ADR-040 with a feedback & flywheel component: explicit per-claim feedback, implicit
signal capture, a weekly triage queue routing low-scoring production queries to the domain panel, and a
standing rule that every confirmed production failure becomes a permanent regression case.

### I3 — No online experimentation
Canary deploys on SLO/error signals (ADR-031) plus offline evals (ADR-019) cannot answer *"did users find
better documents?"* A ranking change that wins on 150 queries and loses in practice is invisible.
**Fix:** a lightweight experiment layer keyed on the acting tenant/user with ranking-variant flags, and
**team-draft interleaving** for retrieval changes — far more sample-efficient than A/B at this traffic
level, which matters because internal-first means low traffic for a long time.

### I4 — Metadata quality has no strategy, and it silently breaks an MVP feature
§2.4 names "missing metadata" as a defining corpus property. ADR-042 supplies a *subject* taxonomy. Nothing
specifies how title, authors, organisation, date, publisher or version are extracted and normalised — and
**"organisation" is an MVP facet (F2)**. Without normalisation, "World Bank", "The World Bank" and "IBRD"
are three facet values, and the faceting the plan sells as MVP is noise.
The free, standard infrastructure for exactly this goes unused: **GROBID** (≈98.6% on header fields;
used by OpenAlex and scite) for header + reference extraction, **ROR** (110k+ organisations with
multilingual aliases) for organisation disambiguation, **Crossref/OpenAlex/DOI** matching for the linked
scholarly layer ADR-002 promises but never builds.
**Fix:** new ADR — a metadata enrichment stage in B1 between normalise and dedup: GROBID-class extraction,
ROR-backed organisation resolution with a confidence threshold and the existing librarian HITL queue for
the tail, Crossref/OpenAlex matching for referenced works, and a per-field `metadata_confidence` surfaced
in the UI. **Reference extraction is also the substrate for F10** — policy→research and policy→policy
citation linkage is Overton's actual differentiator, and the plan defers F10 to B5 while never building
the extraction that makes it possible at any date.

### I5 — Link rot is named as a corpus property and never mitigated
§2.4 lists "continuous churn with dead links." ADR-009 stores the blob, which is necessary and not
sufficient: nothing records *capture datetime*, nothing re-crawls to detect that a document changed at
its URL, and a researcher has no citable, resolvable reference to the version the platform read. Reference
rot affects roughly 1 in 5 STM articles overall and ~7 in 10 of those citing web resources; grey literature
is worse, because there is no publisher of record.
**Fix:** extend ADR-009 with an **acquisition provenance record** (`source_url`, `capture_datetime`,
`http_status`, `content_hash`, robots/ToS basis) and a **re-crawl policy** mapping "content changed at
URL" to a new Document version under the existing Work — ADR-006 already models this and it is currently
unused. Prefer **OAI-PMH / structured APIs over crawling** where repositories offer them (most policy
repositories do), which also retires the crawl-politeness and ToS exposure that ADR-044's "self-built
adapters" currently carry silently. Expose a stable platform permalink per Manifestation so an exported
citation resolves after the origin dies.

### I6 — "VLM is the expensive last resort" is a 2024 premise
ADR-041 tiers local → cloud document-AI → *capped* VLM residual because per-page VLM cost is high. In 2026
open VLM OCR is cheap and strongest precisely on the plan's hardest content. olmOCR is purpose-built for
high-throughput PDF linearisation (a published comparison run costed a Marker-class 10,000-page job at
~$14.84 on an H100); olmOCR 2 (Oct 2025) added RL training for ~+4 points on olmOCR-Bench; Mistral OCR 3
reports 86.1% on tables and 99.9% on base documents across the olmOCR-Bench categories. **olmOCR-Bench's
own splits — degraded old scans, multi-column layouts, tables — are a near-exact description of the
policy grey-literature corpus**, and tables are where ADR-045/046 and R13 place the highest consequence.
**Fix:** keep the tiering *shape*; re-run the *choice* as evidence. Make the escalation-tier bake-off an
explicit ADR-041 obligation measured on **olmOCR-Bench + OmniDocBench** table / old-scan / multi-column
splits plus a local policy sample — this also supplies the parse-quality metric ADR-041 promises and
never defines. Allow a **self-hosted VLM on the ADR-028 GPU pool** to occupy the escalation tier, which
additionally retires ADR-041's residency carve-out (private content currently "never escalates" and fails
to a review queue; in-boundary VLM lets it escalate).

### I7 — Observability traces export the content the rights model exists to contain
§13.5 correctly forbids sourcing *eval* corpora from tenant-private content. ADR-033 then routes every AI
request — *"retrieval set, reranked passages, structured claims"* — into an LLM-observability layer
(Langfuse/Phoenix-class). Those traces contain licensed full text and tenant-private passages. If that
layer is a vendor cloud, the platform **continuously exports exactly what ADR-003's rights model governs**,
to a subprocessor that appears nowhere in the plan.
**Fix:** amend ADR-033 — the AI-observability layer is **self-hosted inside the trust boundary** (Langfuse
core is MIT-licensed and self-hostable with OTel-compatible ingestion), or, if hosted, traces carry
**anchors and hashes rather than passage text** — the identical discipline ADR-040 already applies to the
eval set. Trace retention becomes a per-tenant policy under the audit-log rules, and the vendor is either
eliminated from or named in the C3 subprocessor register.

### I8 — "Insufficient evidence" conflates two very different failures
Abstention as a designed state is right. But the message is identical whether (a) the corpus genuinely
lacks evidence, or (b) evidence exists and the user's entitlement filtered it out — and ADR-038's
`ai_generate` profile refusing readable-but-non-derivable passages is *designed* to produce (b). Telling a
paying institution "insufficient evidence in the available sources" when the truth is "your plan doesn't
cover this source" is a trust failure and a commercial own-goal in the same sentence.
**Fix:** split the state — `insufficient_evidence` vs `evidence_outside_entitlement`, the latter with a
count and an upgrade/request path (never titles or content, which would leak). Add to ADR-025's trust
states, to ADR-043's two-sided SLI **tracked separately** (an entitlement-abstention spike is a packaging
signal, not a quality regression — conflated, it will trigger the wrong investigation), and to the
ADR-031 entitlement gate.

### I9 — Work-level dedup has a review queue but no metric, and over-merge is corrupting
MinHash/LSH → Union-Find over **boilerplate-heavy** government and IGO documents — identical front matter,
standard annexes, repeated legal preambles — is the textbook over-merge condition. Merging two genuinely
different reports into one Work corrupts search results, provenance, and every citation resolving through
it. Nothing measures it; the HITL queue catches what the clusterer flags as ambiguous, not what it merges
confidently and wrongly.
**Fix:** add a **dedup eval slice** to ADR-040 — labelled same-Work and confusable-different-Work pairs,
scored on pairwise precision/recall with **precision weighted above recall** (a missed merge is cosmetic;
a false merge is corrupting). Strip boilerplate before shingling. Alert on cluster-size anomalies. Promote
to the ADR-031 gate.

### I10 — Cost model omits Opus 4.8's primary control, and misclassifies a platform option
Two concrete errors in ADR-032/027/029:
1. **`output_config.effort` is absent from the lever list.** On Opus 4.8 it is *the* primary
   intelligence/latency/cost control (`low`…`max`), and **adaptive thinking is off unless explicitly
   set** — so the plan's cost figures assume a configuration it never states. Effort also interacts with
   I1: a lower effort on the L2 judge and the extraction path is a latency lever as well as a cost one.
2. **"Claude API / Claude-on-AWS (Bedrock)" are treated as interchangeable.** They are not. The
   **Batch API — ADR-032's lever #3, worth 50% — is unavailable on Amazon Bedrock and Vertex AI**, as is
   automatic prompt caching. A residency answer that pushes inference to Bedrock silently deletes two of
   six cost levers. **Claude Platform on AWS** (Anthropic-operated, same-day parity) *does* keep them, and
   is a different product from Bedrock.
**Fix:** add effort as an explicit lever with per-path defaults and require an effort sweep in the
ADR-019 harness. Correct ADR-027/029 to distinguish Claude Platform on AWS from Amazon Bedrock and record
which levers survive each placement. Also name **`inference_geo`** (a first-party request parameter
pinning inference geography) and **zero-data-retention** as contractual/config answers to residency asks
that sit *before* the dedicated-cell and self-hosted-model tiers — cheaper answers the plan currently
skips straight past. Note the constraint: **Claude Fable 5 is unavailable under ZDR** (requires 30-day
retention), so a ZDR commitment bounds future model choice.

### I11 — The research workflow has no terminus: no export, no collections, no MCP
§2.1's job map ends at **"CITE and EXPORT into their own work."** No feature implements it. The only
export in the plan is F14's CSV/XLSX of extracted numbers. A researcher who cannot get a document into
Zotero/EndNote will not adopt the tool regardless of how good the grounding is — this is the most
mundane and most likely adoption failure in the document. Meanwhile MCP has moved from curiosity to
**RFP line-item** for data products.
**Fix:** promote to MVP/fast-follow — **RIS / BibTeX / CSL-JSON export plus rendered citation styles**
(APA/Chicago) for documents, result sets and **saved AI answers, with anchors carried** so a claim stays
checkable outside the platform; **lightweight personal collections** (a private bucket is not F12
collaboration and should not wait behind ReBAC); and a **read-only MCP server** over the existing OpenAPI
surface, resolving under the same ADR-038 predicate profiles — which is nearly free given contract-first
REST and is a genuine differentiator for an AI-native research product.

### I12 — Query understanding is one word
§6.1 shows *"Query understanding — rewrite · complexity route"* and ADR-016 details only the *routing*.
There is no specification of rewriting, expansion, acronym/entity handling, spelling correction, or
NL→facet translation. Two consequences: (a) ADR-040 deliberately allocates **15% of the eval set to
entity/acronym-heavy queries** — "the case pure-vector fails" — with no component designed to handle them
beyond BM25's presence; (b) ADR-014 makes **multilingual a hard requirement** and ADR-040 spends 10% of
the set on non-English, but a multilingual embedding handles the vector half while **BM25 does not cross
languages at all** — so the hybrid's lexical arm is dead weight on exactly those queries and nothing says
what happens instead.
**Fix:** specify the query-understanding stage as a named component with eval-gated sub-parts: a curated
**policy acronym/organisation expansion dictionary** (cheap, high-yield, and fed by the ROR/GROBID work in
I4), spelling/normalisation, and an explicit **cross-lingual strategy** — query translation into corpus
languages for the lexical arm, or a documented decision to run vector-only on non-Latin-script queries.
Note current evidence is *mixed* on generative expansion: HyDE and multi-query underperform vanilla dense
retrieval on precise numerical queries — directly relevant to F14 — so these belong in the ADR-019
bake-off, not in the design by assumption.

### I13 — The grounding gate proves faithfulness, not truth, and the corpus is adversarially writable
L1/L2/L3 prove a claim is supported by a retrieved passage. They do **not** prove the passage is true.
The platform ingests **arbitrary third-party PDFs by design**. Anyone can publish a policy PDF. A
poisoned document that is legitimately in the shared corpus passes every layer of the gate perfectly —
predicates don't help, because the document is not a rights violation, it is just wrong. Published work
(USENIX Security 2025) shows ~5 crafted documents targeting a specific query can steer responses with
>90% success in a corpus of millions.
ADR-044's curated-deep strategy is a **real and underrated mitigation** here and deserves explicit credit
for it — but ADR-044's own revisit trigger is "broaden," which reopens the hole precisely when the
platform is commercially exposed.
**Fix:** state the limit honestly in the plan (the gate is a *faithfulness* guarantee, not a *veracity*
one — a research audience will respect the distinction and punish its absence), and add: a
**source-provenance/trust tier** surfaced in the UI alongside rights; **corroboration for high-stakes
numeric claims** (a figure appearing in exactly one source is flagged, not suppressed — the ADR-046
flagged-cell primitive already exists); corpus-level anomaly detection on a newly-ingested document that
rapidly becomes top-ranked across many queries; and **librarian-allowlisted publisher admission** as the
condition on ADR-044's broaden trigger rather than open crawl.

### I14 — External launch happens with the differentiator switched off
Not a defect in ADR-005's reasoning, but a sequencing consequence nothing names. §1's thesis is
*"policy corpus × AI-native read-and-synthesise UX."* **B4 onboards paying external tenants. B5 delivers
synthesis and cross-document extraction.** So the plan sells commercially against Elicit and Consensus
with the synthesise half absent — and cross-document extraction into a table is *precisely* Elicit's
wedge (independent validations report 94–99% extraction accuracy, one systematic review measuring 99.4%
on 1,511 data points).
Meanwhile F14 ships single-document extraction at MVP and cross-document at B5 — arguably the wrong half
first: single-document extraction competes with reading the PDF; cross-document extraction is the thing
nobody can do by hand.
**Fix:** don't re-litigate ADR-005 — internal-first is right. Do two things: (a) make **"cross-document
extraction matrix over a user-selected document set"** a *named promotion trigger* evaluated at the B3→B4
boundary rather than a B5 default, since it reuses F14's machinery over a set instead of a document and
is far closer than F9 synthesis; (b) state explicitly in §11 that external commercial launch without any
cross-document capability is a **known competitive exposure**, so the decision to accept it is a decision
rather than an oversight.

---

## 5. Nice-to-have

- **N1 — Corpus coverage transparency.** A research audience needs to know what is *not* indexed to trust
  what is. A "what's covered" surface (sources, date ranges, counts, last-crawled) is cheap and directly
  supports the research-integrity positioning.
- **N2 — Result diversification.** Work-level dedup removes duplicates; nothing stops ten results from one
  organisation dominating page one. MMR-style diversification or per-organisation capping is small work
  with a large perceived-quality effect on a corpus with heavy publisher skew.
- **N3 — Ranking signals beyond text relevance.** Policy research is recency- and authority-sensitive;
  neither enters ranking. Add as eval-tuned features with per-intent weights, not hardcoded boosts.
- **N4 — RTL / Urdu interface.** ADR-014 makes multilingual a hard requirement and ADR-040 spends 10% of
  the eval set on it, but the frontend plan never mentions i18n or RTL — and an anchor-highlight overlay
  over RTL text is an engineering problem, not a translation task. LUMS is in Pakistan.
- **N5 — Takedown / erasure workflow.** Crawled open content attracts removal requests; GDPR and tenant
  DSRs reach uploads. There is per-tenant hard-delete but no process, no SLA, and no rule for exported
  citations pointing at removed content — ADR-036's "unresolvable" state is the right primitive, reuse it.
- **N6 — Structured outputs / strict tool use.** ADR-015 says "a JSON/tool schema." Naming `strict: true`
  and `output_config.format` makes schema validity a *guarantee*, removing a class of parse-failure
  retries from the grounding hot path.
- **N7 — Prompt injection: use the operator channel.** ADR-019's "delimiting + instruction hierarchy" is
  the 2024 answer. Opus 4.8 supports mid-conversation `role: "system"` messages — a non-spoofable operator
  channel that is also cache-preserving. Combined with spotlighting/data-marking of retrieved passages,
  this is materially stronger than delimiters. Worth an ADR-019 amendment.
- **N8 — Rerank score is not confidence.** The cross-encoder scores *child* chunks while generation runs
  on the closure. State that rerank score is a selection signal only, so it never leaks into ADR-025's
  surfaced-confidence display, where it would be quietly misleading.

---

## 6. Adversarial self-questioning

**"Where does this plan produce a mediocre product?"**
Not in correctness — in *adoption*. As scoped at MVP it is a very well-grounded single-document PDF
reader with cited Q&A. The differentiating half (synthesis, cross-document extraction) is deferred past
external launch (I14), the workflow terminus (export/cite/collect) is unbuilt (I11), and the retrieval
stack is at a ceiling a competitor can measurably beat (C5). A researcher's honest reaction could be
"impressive, but I'll keep using Elicit and Zotero." Every one of those is fixable and none requires
re-architecting.

**"What fails at scale?"**
Filtered recall, silently (C4) — the failure mode that produces no error, no alert, and no gate failure
while degrading every entitlement-constrained user. Second: latency, where the reranker alone consumes
the interactive budget (I1) and the per-claim L2 fan-out adds unbudgeted serial latency to every answer.
Third: the cache, which is *introduced* to solve scale and *creates* the plan's highest-impact risk (C2).

**"What would a skeptical expert reviewer flag first?"**
The streaming contradiction (C1) — it is a one-paragraph read, visible to any reviewer who holds §7.4 and
§4.2 side by side, and it undermines confidence in the coherency review's completeness. Then the total
absence of a compliance posture (C3) in a document that names universities and government agencies as the
market.

**"What did the coherency review structurally miss?"**
It traced four *chains* and verified handoffs between ADRs. It did not audit for **components present in
the plan but absent from every chain**. The cache (C2) and the observability layer (I7) are both in the
plan, both handle controlled content, and both appear in zero chain diagrams. A fifth chain — *"where does
tenant content physically travel?"* — would have caught both, and should be added as a standing review.

**"Is anything here re-litigating a settled decision?"**
Deliberately not. C4 sharpens ADR-008's rationale without changing the choice. C5, I4, I5 and I6 all
*fit inside* ADR-009's staged-artifact model without altering it — which is itself evidence the data
architecture is sound. I14 explicitly declines to reopen ADR-005. The two findings that genuinely change
scope are C3 (new workstream) and I11 (features promoted into MVP).

**"What is the plan unusually good at, that should not be traded away to fix any of this?"**
Three things: L3 exact numeric reconciliation (ADR-046) is a better idea than anything shipping in this
category; ADR-040's anchor-referencing eval set (labels carry no licensed text, so the set lives in the
repo and runs in CI) is elegant and rare; and ADR-038's separation of visibility from attribution is the
kind of defect most teams discover from a finance report a year in. None of the fixes below touch these.

---

## 7. Edits to `ARCHITECTURE_PLAN.md`

*(Rows serving **C1–C5 were applied on 2026-07-21**. Rows serving Important findings only — marked
🔶 — were **not** applied and remain proposals.)*

| § | Change | Finding |
|---|---|---|
| §1 Executive summary | Add a **fifth commitment**: *"The platform is buyable — assurance, accessibility conformance and data-protection posture are engineered, not appended."* | C3 |
| §2.3 NFRs | Replace `AI first-token < 3s` with the three-part SLO: `first-source <1s` / `first-verified-claim <3s` / `answer-complete P95`. Replace `search P95 <1s` with the per-path split. Add `filtered recall@k under predicate profile` as an NFR. Add `WCAG 2.2 AA, published ACR`. | C1, C4, I1, C3 |
| §3 Architecture diagram | Add the **answer/entitlement cache** as a first-class node with the predicate arrow attached. Add the **metadata enrichment** and **contextual augmentation** stages to the ingestion box. | C2, C5, I4 |
| §4.1 Chain A | Add the cache to the diagram and to the "why it holds" properties as a fifth. | C2 |
| §4.2 Chain B | Redraw the terminal segment as pipelined **verify-then-emit**; add the honest scope note that the gate guarantees faithfulness, not veracity. | C1, I13 |
| **§4.5 (new) Chain E — Content residency** | New chain: *where does controlled content physically travel?* Traces stores, cache, traces/telemetry, model providers, eval sets, exports. This is the review that would have caught C2 and I7. | C2, I7 |
| §5.3 / §5.4 Ingestion & chunking | ✅ **Contextual augmentation** stage + the never-citable rule. 🔶 *Not applied:* metadata enrichment, acquisition provenance, re-crawl policy. | C5 · 🔶 I4, I5 |
| §6.1 Pipeline | ✅ Three invariants restated (filtered recall measured; gate before emission). 🔶 *Not applied:* expanding "query understanding" into a specified stage. | C1, C4 · 🔶 I12 |
| §6.2 Ranking | ✅ Contextual retrieval as the upstream lever; per-path latency noted; rerank score is a selection signal only. 🔶 *Partially:* sub-200 ms reranker candidates flagged, not yet a gate criterion. | C5 · 🔶 I1 |
| §7.1 Tenancy | ✅ Cache row added to the isolation-by-data-class table. | C2 |
| §7.4 API | ✅ SSE rewritten as three-kind verified-claim streaming. 🔶 *Not applied:* read-only MCP surface. | C1 · 🔶 I11 |
| §7.5 Frontend | ✅ Accessible text-mode reading path; verified-only claim rendering; confidence never from rerank score. 🔶 *Not applied:* `evidence_outside_entitlement` state, export/collections. | C1, C3 · 🔶 I8, I11 |
| §7.6 Security | 🔶 **Not applied** — corpus-integrity layer, operator-channel injection defence. | 🔶 I13, N7 |
| §8.1 Topology | 🔶 **Not applied** — Claude Platform on AWS vs. Bedrock, `inference_geo`, ZDR. | 🔶 I10 |
| §8.3 SLOs | ✅ Per-path latency table; filtered-recall, cache-isolation and accessibility SLIs added. | C1, C2, C4, C3 |
| §8.4 Observability | 🔶 **Not applied** — tracked as the one open cell in Chain E. | 🔶 I7 |
| **§9 Gates** | ✅ **Fourth gate added** (accessibility + assurance); gate 1 +cache cases; gate 3 +filtered recall, +never-retract, +no-anchor-into-generated-context. 🔶 *Not applied:* dedup slice. | C2, C3, C4, C1, C5 · 🔶 I9 |
| §10 Cost | ✅ Contextual-augmentation cost line. 🔶 *Not applied:* `effort` lever, Bedrock lever loss. | C5 · 🔶 I10 |
| §11 Roadmap | ✅ B0 +compliance track · B1 +contextual augmentation · B2 +ACR, accessible reader, filtered-recall slice · B3 +verify-then-emit · B4 +SOC 2 II window, Art. 50. 🔶 *Not applied:* metadata/provenance, export/collections, cross-doc extraction trigger. | C1, C3, C4, C5 · 🔶 I4, I11, I14 |
| §12 Risks | ✅ **R14** cache leak · **R15** silent filtered-recall degradation · **R16** procurement blocked. 🔶 *Not applied:* R17 corpus poisoning. | C2, C4, C3 · 🔶 I13 |
| **§4.5 Chain E** *(new)* | ✅ Content-residency enumeration added as a standing review artifact, with the observability cell left explicitly open. | C2 · surfaces 🔶 I7 |
| §13.6 / §16.2 *(new)* | ✅ Phase 7 recorded, including the coherency review's structural blind spot; open backlog surfaced in the plan itself. | all |

---

## 8. New ADRs

*(Numbering continues from 046. None supersedes an existing decision; those marked **amend** modify
rationale or add obligations to an existing ADR rather than replacing it.)*

**Written and accepted 2026-07-21 — now in [`plan/decisions/ADR.md`](plan/decisions/ADR.md):**

| # | Decision | Serves |
|---|---|---|
| **047** | Grounded answers stream **claim-by-claim after verification**; the reader never renders an unverified claim; SLOs restate as first-source / first-verified-claim / answer-complete | C1 |
| **048** | Every cache entry is **entitlement-bearing** — keyed on the resolved predicate profile, anchor-tracked for revocation, no cross-tenant semantic caching | C2 |
| **049** | A **compliance & assurance track** runs from B0: SOC 2 II readiness, WCAG 2.2 AA + ACR at B2, DPA/subprocessors/retention, explicit FedRAMP out-of-scope decision | C3 |
| **050** | *(amends ADR-008/013/019)* **Filtered retrieval recall is a measured property**: iterative index scans, partition/partial indexes on control fields, recall-under-predicate eval slice, and a filtered-recall migration trigger | C4 |
| **051** | **Contextual chunk augmentation** is a B1 ingestion stage producing a durable artifact; indexed and embedded but never citable | C5 |

**Drafted, not written — the backlog. These numbers are reserved, not allocated:**

| # | Decision | Serves |
|---|---|---|
| 052 | **Metadata enrichment & identifier resolution** (GROBID / ROR / Crossref–OpenAlex) with confidence thresholds and librarian HITL; substrate for F10 | I4 |
| 053 | **Acquisition provenance & re-crawl**: capture record per fetch, change→new Document version, API/OAI-PMH preferred over crawl, platform permalinks | I5 |
| 054 | **Feedback flywheel & online experimentation**: explicit + implicit signals, production→golden-set triage, interleaving for ranking changes | I2, I3 |
| 055 | **Research workflow surface**: RIS/BibTeX/CSL export with anchors, citation styles, personal collections, read-only MCP server under the same entitlement profiles | I11 |
| 056 | **Corpus integrity**: source-trust tier, single-source numeric flagging, ingestion anomaly detection, allowlisted publisher admission as the condition on broadening | I13 |
| 057 | *(amend ADR-041)* Parse-tier selection is **benchmark-gated** (olmOCR-Bench / OmniDocBench + local sample); a self-hosted VLM may occupy the escalation tier, retiring the residency carve-out | I6 |
| 058 | *(amend ADR-033)* **AI-observability traces stay inside the trust boundary** — self-hosted, or anchors and hashes rather than passage text | I7 |
| 059 | *(amend ADR-032/027/029)* `effort` is a first-class cost lever; **Claude Platform on AWS ≠ Amazon Bedrock**; `inference_geo` and ZDR precede the cell/self-host tiers as residency answers | I10 |
| 060 | **Abstention is typed**: `insufficient_evidence` vs `evidence_outside_entitlement`, separately monitored and separately gated | I8 |
| 061 | **Query understanding is a specified stage**: acronym/organisation expansion, normalisation, explicit cross-lingual strategy — each eval-gated, none assumed | I12 |

---

## 9. Sources

Best-in-class products — [Elicit](https://elicit.com/) · [How we evaluated Elicit Systematic Review](https://elicit.com/blog/how-we-evaluated-elicit-systematic-review) · [Evaluating Elicit as a semi-automated second reviewer (2025)](https://journals.sagepub.com/doi/10.1177/08944393251404052) · [Elicit vs Consensus vs Semantic Scholar (2026)](https://thedrive.ai/blog/elicit-vs-consensus-ai-research-tools) · [Overton — a bibliometric database of policy document citations](https://direct.mit.edu/qss/article/3/3/624/112760/Overton-A-bibliometric-database-of-policy-document) · [Understanding policy-to-policy citations](https://www.overton.io/understanding-policy-to-policy-citations)

Retrieval — [Anthropic: Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval) · [Claude Cookbook: contextual embeddings](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) · [Hybrid Search: BM25, Vector & Reranking Reference 2026](https://www.digitalapplied.com/blog/hybrid-search-bm25-vector-reranking-reference-2026) · [Enterprise RAG Architecture](https://www.applied-ai.com/briefings/enterprise-rag-architecture/) · [Query rewriting, HyDE, multi-query, decomposition](https://www.kunwar.page/chapter/063-query-rewriting-hyde-multi-query-query-decomposition) · [From BM25 to Corrective RAG (text-and-table benchmark)](https://arxiv.org/html/2604.01733v1) · [Cross-lingual IR with multilingual LLMs](https://arxiv.org/pdf/2510.00908)

Reranking & vector scale — [Reranker models compared: Cohere vs Voyage vs Jina vs BGE](https://particula.tech/blog/reranker-models-compared-cohere-voyage-jina-bge-latency-ndcg) · [Latency benchmark: Cohere rerank 3.5](https://zeroentropy.dev/articles/lightning-fast-reranking-with-zerank-1/) · [pgvector vs Qdrant production benchmarks 2026](https://markaicode.com/vs/pgvector-vs-qdrant/) · [Vector databases compared 2026](https://layerbase.com/blog/vector-databases-compared-2026)

Eval & grounding — [RAG evaluation survey: frameworks, metrics, methods](https://evalscope.readthedocs.io/en/latest/blog/RAG/RAG_Evaluation.html) · [Braintrust: what is RAG evaluation](https://www.braintrust.dev/articles/what-is-rag-evaluation) · [The RAG Flywheel — systematically improving RAG](https://567-labs.github.io/systematically-improving-rag/) · [Feedback collection](https://567-labs.github.io/systematically-improving-rag/workshops/chapter3-1/) · [Implicit feedback and click-through data for RAG](https://medium.com/thirdai-blog/cross-the-chasm-with-rag-implicit-feedback-and-click-through-data-a9eee6e7ec47)

Streaming verification — [SentGuard: sentence-level streaming guardrails](https://arxiv.org/html/2606.02041) · [NVIDIA NeMo Guardrails output streaming](https://developer.nvidia.com/blog/stream-smarter-and-safer-learn-how-nvidia-nemo-guardrails-enhance-llm-output-streaming/) · [Guardrails AI: rewriting LLM streaming for validation failures](https://guardrailsai.com/blog/how-we-rewrote-llm-streaming-to-deal-with-validation-failures)

Multi-tenancy & security — [OWASP LLM08:2025 Vector and Embedding Weaknesses](https://genai.owasp.org/llmrisk/llm08-excessive-agency/) · [OWASP LLM Top 10 2025 update](https://ironcorelabs.com/blog/2025/owasp-llm-top10-2025-update/) · [Multi-tenant RAG data isolation (2026)](https://truto.one/blog/how-to-architect-strict-data-isolation-in-multi-tenant-rag-pipelines/) · [Securing RAG pipelines in enterprise SaaS](https://www.csoonline.com/article/4163888/securing-rag-pipelines-in-enterprise-saas.html) · [RAG security: the forgotten attack surface](https://christian-schneider.net/blog/rag-security-forgotten-attack-surface/) · [RAG data poisoning guide](https://beyondscale.tech/blog/rag-security-data-poisoning-guide)

Compliance & accessibility — [FedRAMP vs SOC 2 (2026)](https://lowerplane.com/blog/fedramp-vs-soc-2/) · [Leveraging SOC 2 Type II for FedRAMP](https://www.schellman.com/blog/federal-compliance/how-to-leverage-your-soc-2-type-ii-for-fedramp-certification) · [AI for federal agencies: FedRAMP, ATO](https://ibl.ai/blog/ai-for-federal-agencies-fedramp-ato) · [ADA's 2026 deadline: what tech vendors need to know](https://axesslab.com/adas-new-2026-deadline-what-tech-vendors-need-to-know/) · [Higher-ed procurement, VPAT & WCAG](https://accessibe.com/blog/knowledgebase/how-higher-education-institutions-evaluate-vendors) · [What is a VPAT? Guide to ACRs in 2026](https://www.levelaccess.com/blog/vpats-and-acrs-what-you-need-to-know/) · [EU AI Act Article 50 transparency rules](https://artificialintelligenceact.eu/transparency-rules-article-50/) · [EU AI Act compliance calendar 2026–27](https://www.legiscope.com/blog/eu-ai-act-timeline-deadlines.html)

Ingestion & metadata — [olmOCR paper](https://olmocr.allenai.org/papers/olmocr.pdf) · [olmOCR toolkit](https://github.com/allenai/olmocr) · [OmniDocBench](https://github.com/opendatalab/OmniDocBench) · [OCR structure benchmark: Mistral OCR vs open parsers vs frontier VLMs](https://github.com/ukanwat/ocr4-structure-benchmark) · [When good OCR is not enough: OCR robustness for RAG](https://arxiv.org/pdf/2605.00911) · [GROBID](https://github.com/grobidOrg) · [GROBID overview](https://ercim-news.ercim.eu/en100/r-i/grobid-information-extraction-from-scientific-publications) · [ROR](https://ror.org/about/) · [How OpenAlex works](https://help.openalex.org/hc/en-us/articles/28932712154391-How-does-OpenAlex-work) · [Archiving web-based references: reference rot](https://onlinelibrary.wiley.com/doi/full/10.1002/leap.1560) · [Collecting the evidence: access to grey literature for public policy](https://www.tandfonline.com/doi/full/10.1080/00048623.2015.1081712)

Observability & agents — [Langfuse observability](https://langfuse.com/docs/observability/overview) · [Self-hosted Langfuse and the EU AI Act](https://wz-it.com/en/blog/langfuse-llm-observability-eu-ai-act-logging/) · [Enterprise Deep Research (Salesforce)](https://arxiv.org/abs/2510.17797) · [The state of MCP servers in 2026](https://tooldirectory.ai/blog/state-of-mcp-servers-2026) · [Enterprise MCP use-cases roadmap 2026](https://www.cdata.com/blog/enterprise-mcp-use-cases-roadmap-2026)

Claude platform facts (model IDs, pricing, caching minimums, Batch/caching availability by platform, `inference_geo`, ZDR constraints, `effort`, mid-conversation system messages) verified against the bundled `claude-api` skill reference, 2026-07-21.
