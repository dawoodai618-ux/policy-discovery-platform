# Phase 1 — Requirements, Users, Constraints & Landscape

> **Purpose.** Establish who we serve, what they need, the constraints we operate
> under, and where this platform sits in the competitive/academic landscape. This is
> the foundation every later phase (data → AI → application → infra) reasons against.
>
> **Method.** Research → self-interrogation (≥2 options per hard question) →
> decisions (see [`decisions/ADR.md`](decisions/ADR.md), ADR-001…005) → this output.
> Landscape claims are grounded in sources cited at the end.

---

## 1. Executive summary

We are planning a **multi-tenant, AI-native discovery platform for policy papers and
grey literature**. Its center of gravity is the corpus that Overton and Policy Commons
*index* (think-tank reports, working papers, government/IGO/NGO documents, briefs) but
that no one wraps in a modern generative **read-and-synthesize** experience. It serves
**internal WIT/LUMS researchers and external paying institutions from one platform**
(ADR-001), differentiates by owning the intersection of *policy corpus* × *best-in-class
AI reading UX* (ADR-002), sources its corpus through **open + licensed + tenant-private**
channels with per-document rights (ADR-003), treats **AI correctness as a hard release
gate** (ADR-004), and ships an **internal-first MVP of search + read + grounded
single-document AI** (ADR-005).

The five decisions above are the spine of this phase. The rest of this document is the
evidence and reasoning that produced them, plus the requirements later phases inherit.

---

## 2. Users & jobs-to-be-done

### 2.1 Personas

| Persona | Who | Primary jobs-to-be-done (JTBD) | Success looks like |
|---|---|---|---|
| **Policy researcher** (core) | Faculty, research fellows, PhD/grad researchers at WIT/LUMS and tenant institutions | Find the right policy documents fast; read/skim long PDFs efficiently; extract claims *with sources*; understand a topic across many documents; cite reliably | Answers a policy question in minutes with traceable citations, not a day of PDF wrangling |
| **Analyst / think-tank staff** (external tenant) | Researchers at think tanks, gov agencies, NGOs | Monitor a policy area; assemble evidence for a brief; track who cites what | Trustworthy, current, exportable evidence with provenance |
| **Librarian / research-support** | University library & research-support staff | Curate collections; manage institutional access & entitlements; ensure licensing compliance | Configures tenant access and private collections without engineering help |
| **Tenant administrator** | IT/procurement owner at a subscribing institution | Provision users (ideally via SSO); manage seats/plan; see usage | Onboards their institution self-sufficiently; isolation from other tenants is guaranteed |
| **Platform administrator** (internal, WIT/LUMS) | Our own ops/product team | Operate ingestion; monitor quality/cost; manage tenants and the shared corpus | Corpus stays fresh, AI quality gates hold, unit costs stay sane |
| **Student / occasional reader** (internal) | Undergrads, course users | Discover and read policy material for coursework | Google-simple search that returns credible, readable policy sources |

> **Note on "WIT":** the brief pairs WIT with LUMS (Lahore University of Management
> Sciences) as the two anchor institutions. The exact identity/scale of "WIT" is an
> **open question for the user** (§8) — it changes early corpus and persona weighting.

### 2.2 The core job, visualized

```mermaid
flowchart LR
    A[Researcher has a<br/>policy question] --> B[DISCOVER<br/>find relevant policy docs]
    B --> C[READ<br/>skim / navigate long PDFs]
    C --> D[EXTRACT<br/>claims + evidence, cited]
    D --> E[SYNTHESIZE<br/>across documents]
    E --> F[CITE & EXPORT<br/>into their own work]
    B -. today: slow, fragmented .-> B
    C -. today: manual PDF wrangling .-> C
    D -. today: copy-paste, error-prone .-> D
    style B fill:#e3f2fd,stroke:#1565c0
    style C fill:#e3f2fd,stroke:#1565c0
    style D fill:#e3f2fd,stroke:#1565c0
    style E fill:#fff3e0,stroke:#e65100
    style F fill:#e8f5e9,stroke:#2e7d32
```

MVP (ADR-005) targets **DISCOVER → READ → EXTRACT** (single-document). **SYNTHESIZE**
(cross-document) is a deliberate post-MVP step because it multiplies hallucination risk
against ADR-004.

---

## 3. Requirements

### 3.1 Functional requirements

Priority: **M** = MVP (ADR-005), **F** = fast-follow, **L** = later roadmap.

| # | Capability | Priority | Notes |
|---|---|---|---|
| F1 | **Hybrid search** (keyword + semantic) over policy corpus | M | Detailed design in P3; must handle grey-literature messiness |
| F2 | **Faceted filtering** (source type, organization, date, topic, region, tenant scope) | M | Facets depend on P2 metadata model |
| F3 | **In-app document reader** (view PDF/HTML, navigate, jump to passage) | M | Passage anchoring feeds citation grounding |
| F4 | **Grounded single-doc AI summary** (with citations to passages) | M | Must satisfy ADR-004 grounding gate |
| F5 | **Grounded Q&A over a single document** (cited answers) | M | "Insufficient evidence" over fabrication |
| F6 | **Provenance & rights display** (source, license, full-text vs abstract-only) | M | Direct requirement of ADR-003 |
| F7 | **Saved searches + alerts** (notify on new matching documents) | F | Overton/Policy Commons both offer this; table stakes |
| F8 | **Tenant-private collection upload** (institution's own documents, searchable) | F | Immediate value + moat (ADR-003c) |
| F9 | **Cross-document synthesis** (compare/aggregate across many papers, cited) | L | Highest hallucination risk; gated by evals |
| F10 | **Citation / impact graph** (who cites whom, policy-to-policy + policy-to-scholarship) | L | Overton's signature feature; a strong differentiator to match later |
| F11 | **Auto-tagging / taxonomy classification** | F | Human-in-the-loop; P3 |
| F12 | **Collaboration** (shared collections, annotations, export to reference managers) | L | Post-MVP |
| F13 | **Subscription & entitlement management** (plans, seats, SSO) | F/L | Internal-first MVP defers self-serve billing; P4/P5 |

### 3.2 Non-functional requirements

| Category | Requirement (target) | Rationale / source |
|---|---|---|
| **AI correctness** | Every AI output grounded + cited; gated by relevance + grounding evals before release; surfaces uncertainty | ADR-004; the core trust asset |
| **Search latency** | Interactive search P95 < ~1s; AI answer first-token < ~3s | Research UX must feel instant; validated in P3/P5 |
| **Retrieval quality** | Tracked via nDCG/MRR on a labeled policy query set; regressions block release | Best-practices §7 verification gates |
| **Multi-tenancy & isolation** | No tenant can ever see another tenant's private data or AI derivatives; enforced, testable | ADR-001; brief's "first-class isolation" |
| **Availability** | Business-hours-critical for research; target 99.9% for search/read; degrade AI gracefully | External subscribers pay for uptime |
| **Freshness** | Corpus updated on a regular cadence (target: weekly for tracked sources) | Overton updates weekly — parity expectation |
| **Compliance & data rights** | Per-document license enforcement; respect redistribution limits; PII handling for uploaded/tenant data | ADR-003; legal exposure |
| **Cost / unit economics** | Sane cost per tenant / per query / per document at 10× corpus and 10× tenants | Brief; modeled in P5 |
| **Security & privacy** | Tenant data protection; prompt-injection defense on ingested third-party content; least-privilege | Best-practices §9; P4 |
| **Accessibility & UX** | Best-in-class, accessible (WCAG-aware) reading experience | Positioning; P4 |
| **Auditability** | AI outputs traceable to source passages; ingestion provenance retained | Research integrity + rights |

### 3.3 The 10× stress test (what breaks at scale)

| Dimension | 1× (start) | 10× | What breaks / must be designed for |
|---|---|---|---|
| Corpus size | ~10²–10⁴ curated docs (internal) growing toward millions via public sources | 10× documents | Embedding + storage cost; index build time; dedup at scale (P2) |
| Tenants | 2 (WIT, LUMS) | 20+ paying institutions | Isolation blast radius; noisy-neighbor; per-tenant cost attribution (P4/P5) |
| Query volume | internal pilot load | 10× QPS | Vector search + LLM inference cost & latency; caching (P3/P5) |
| AI usage | single-doc summaries | synthesis over large sets | Token cost explosion; grounding harder over more sources (P3, ADR-004) |

These are flagged now so P2–P5 explicitly answer them rather than discovering them late.

---

## 4. The corpus

The corpus is the product's foundation and its hardest data problem (why ADR-002/003
matter). Characterization at requirements altitude — the *design* is Phase 2.

| Attribute | Reality for policy papers / grey literature |
|---|---|
| **Source types** | Think-tank reports, working/discussion papers, govt & IGO/NGO documents, policy briefs, white papers; plus linked scholarly articles as secondary evidence |
| **Publishers** | Tens of thousands of orgs (Overton crawls a curated list of 30,000+; Policy Commons spans 27,500+ organizations) — highly fragmented |
| **Formats** | Mostly PDF (often long, sometimes scanned → OCR needed), some HTML; inconsistent structure |
| **Identifiers** | Frequently **no DOI**; grey literature lacks stable IDs (Policy Commons invented a "COI" to compensate) → dedup and citation-linking are hard |
| **Rights/licensing** | A patchwork: some open, some redistribution-restricted, some paywalled scholarly full text, some tenant-private | 
| **Growth** | Continuous; freshness matters (weekly-cadence expectation) |
| **Quality issues** | Dead links / orphaned content, duplicates across sources, OCR noise, missing metadata |

**Implication carried to P2:** grey-literature messiness (parsing, OCR, dedup, absent
identifiers, per-source rights) is a **primary design concern, not an edge case.**

---

## 5. Competitive & academic landscape

### 5.1 The two camps — and the gap we occupy

```mermaid
quadrantChart
    title Corpus focus vs. AI-native read/synthesize experience
    x-axis "Scholarly articles" --> "Policy / grey literature"
    y-axis "Index & metrics only" --> "AI read & synthesize"
    quadrant-1 "Our target white space"
    quadrant-2 "AI scholarly assistants"
    quadrant-3 "Classic scholarly indexes"
    quadrant-4 "Policy indexes"
    "Google Scholar": [0.15, 0.20]
    "Semantic Scholar": [0.25, 0.45]
    "Elicit": [0.30, 0.80]
    "Consensus": [0.28, 0.78]
    "scite": [0.22, 0.55]
    "Overton": [0.85, 0.30]
    "Policy Commons": [0.80, 0.22]
    "THIS PLATFORM": [0.82, 0.85]
```

### 5.2 Who does what (and the gap)

| Product | Corpus | Strength | Weakness / gap we exploit |
|---|---|---|---|
| **Overton** | ~25M+ policy & grey-lit documents; ~10M policy-to-policy + ~28M policy-to-DOI citations; crawls 30,000+ orgs; weekly updates; AI-generated doc overviews | The definitive policy citation/impact index; unmatched coverage | Built for **impact measurement**, not researcher read/synthesize workflows; not an AI-native reading tool |
| **Policy Commons** (Coherent Digital) | 7.5M+ think-tank/IGO/NGO items; COI identifiers; archives orphaned content | Broad grey-lit full-text aggregation; preservation | Aggregation/library product; little generative AI reading/synthesis |
| **Semantic Scholar** | ~200M+ scholarly papers | Free large-scale scholarly discovery, TLDRs, open API | Scholarly, not policy/grey-lit; light on synthesis |
| **Elicit / Consensus** | Scholarly literature | Best-in-class AI Q&A / structured review over **papers** | Scholarly-only; weak on grey literature / policy documents |
| **scite** | Scholarly citations | Citation *context* (supporting/contradicting) | Scholarly-only; citation-context, not reading |
| **Google Scholar** | Everything scholarly | Ubiquitous free discovery | No AI synthesis, no policy focus, no tenancy/curation |

**Differentiation thesis (ADR-002):** incumbents own **one** of two factors —
*policy/grey-literature corpus* (Overton, Policy Commons) **or** *AI-native
read/synthesize UX* (Elicit, Consensus). We win by owning their **intersection**, for a
policy-research audience, delivered as multi-tenant SaaS with tenant-private corpora
(a capability none of the above offer to institutions).

---

## 6. Constraints

| Type | Constraint | Consequence |
|---|---|---|
| **Audience** | Two audiences at once (internal + external tenants) | Multi-tenancy is first-class (ADR-001) |
| **Trust** | Research audience; wrong citations are fatal | AI-correctness release gate (ADR-004) |
| **Data rights** | Licensing patchwork; redistribution limits; paywalled full text | Per-document rights model (ADR-003) — hard requirement on P2/P4 |
| **Economics** | Subscription SaaS; must stay sane at 10× | Cost modeled per tenant/query/doc (P5) |
| **AI stack** | Default to latest, most capable Claude models (Opus 4.8 / Claude 5) | P3 model selection anchors here; fallback strategy still needed |
| **Region / compliance** | WIT/LUMS + international tenants (LUMS is in Pakistan) | Data-residency/compliance is an **open question** (§8) → affects P5 infra/region |
| **Team / timeline / budget** | Not yet specified | **Open questions** (§8) — shape MVP sequencing and roadmap (P5) |
| **Greenfield** | No repo/code yet | Free to choose stack (P5); monorepo recommended per best-practices §2.2 |

---

## 7. Self-interrogation (the hard questions, argued)

The senior-architect questions this phase had to resolve. Each was argued with ≥2
options; the winning answers are recorded as ADRs — summarized here with the reasoning.

1. **One platform or two products (internal vs. commercial)?** → **One multi-tenant
   platform (ADR-001).** A separate internal-first tool would force a painful retrofit
   of isolation/billing — exactly the bolt-on the brief forbids. Internal use also
   hardens the paid product.
2. **What are we, exactly — a policy tool or another academic search engine?** →
   **Policy/grey-literature-centric, AI-native (ADR-002).** Competing head-on with free,
   well-funded scholarly-discovery tools offers no differentiation and ignores the
   "policy papers" mandate.
3. **Where does the corpus come from without legal exposure?** → **Hybrid open +
   licensed + tenant-private, rights tracked per document (ADR-003).** Crawl-only risks
   redistribution of restricted content; license-only is costly and depends on a
   competitor-supplier. A per-document rights model is unavoidable, so design it in.
4. **How do we prevent the wrong-citation failure that kills trust?** → **AI correctness
   as a release gate; nothing ungrounded ships; evals gate features (ADR-004).** The
   alternative — ship fast, guardrail later — risks a reputationally fatal incident.
5. **What is the smallest MVP that still proves the thesis?** → **Search + read +
   grounded single-doc AI, internal-first (ADR-005).** Cross-doc synthesis is deferred
   because it multiplies hallucination risk; search+read-only abandons the differentiator.
6. **What breaks at 10×?** → Answered structurally in §3.3 and handed to P2–P5 as
   explicit design obligations (embedding/storage cost, isolation blast radius, LLM
   token/latency cost, synthesis grounding at scale).
7. **Who is "WIT," and what region/compliance regime binds us?** → **Unresolved; raised
   as open questions (§8)** because they change corpus weighting and infra/region (P5).

---

## 8. Open questions for the user

These materially affect later phases; answers are requested before or during the phase noted.

1. **"WIT" identity & scale** — which institution is WIT, and how large/what discipline
   focus? (Affects personas + early corpus weighting.) *(needed by P2)*
2. **Data residency / compliance** — LUMS is in Pakistan; will external tenants impose
   region or regulatory requirements (e.g., EU/GDPR, government-agency rules)? *(P4/P5)*
3. **Existing licensed content** — what subscriptions/agreements do WIT/LUMS already
   hold that we can build the licensed channel on? *(P2/P3)*
4. **Partnerships vs. self-crawl** — appetite for licensing Overton/Policy Commons-style
   feeds vs. building our own crawl of public sources? *(P2 — corpus acquisition)*
5. **Budget, team size, and target timeline** — shapes MVP sequencing and the P5 roadmap.
6. **Initial corpus scope** — launch broad (crawl many orgs) or curated-deep (a focused
   set of high-value policy sources WIT/LUMS care about)? *(P2)*
7. **Business model specifics** — plan tiers, per-seat vs. per-institution, metered AI
   usage? *(P4/P5)*

---

## 9. What Phase 2 inherits (handoff preview)

- **Corpus is policy/grey-literature-first** (ADR-002): parsing, OCR, dedup, and absent
  stable identifiers are primary problems.
- **Three acquisition channels + per-document rights model** (ADR-003): every document
  needs provenance + license + entitlement (who sees it, full-text vs abstract-only,
  whether AI derivatives may be served).
- **Tenancy is a schema dimension from day one** (ADR-001): including tenant-private
  collections alongside the shared corpus.
- **Grounding needs passage-level anchoring** (ADR-004): the data model must support
  citing a *specific passage*, so chunking/anchoring is a P2 concern feeding P3.
- **10× cost/scale obligations** (§3.3) are explicit design targets for storage,
  embeddings, and indexing.

---

## Sources

- Overton — coverage, weekly updates, policy-to-policy citations, AI overviews:
  [Overton Index](https://www.overton.io/overton-index) ·
  [Understanding policy-to-policy citations](https://www.overton.io/understanding-policy-to-policy-citations) ·
  [Overton coverage & comparison (Knowledge Base)](https://help.overton.io/article/what-is-overtons-coverage-and-how-does-it-compare-to-other-systems/) ·
  [Overton: A bibliometric database of policy document citations (QSS, MIT Press)](https://direct.mit.edu/qss/article/3/3/624/112760/Overton-A-bibliometric-database-of-policy-document)
- Policy Commons — grey-literature aggregation, COI identifiers, org counts:
  [Policy Commons (Coherent Digital)](https://coherentdigital.net/commons/policy-commons) ·
  [Policy Commons — UW-Madison Libraries](https://search.library.wisc.edu/database/UWI60706)
- AI research-discovery tool landscape (Elicit / Consensus / Semantic Scholar / scite):
  [Elicit vs Consensus (2026)](https://paperguide.ai/blog/elicit-vs-consensus/) ·
  [Elicit vs Consensus vs Semantic Scholar](https://thedrive.ai/blog/elicit-vs-consensus-ai-research-tools)

*Phase 1 completed 2026-07-21. Decisions ADR-001…005. Re-verify landscape facts before
relying on them — this market moves quickly.*
