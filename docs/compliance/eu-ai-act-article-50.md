# EU AI Act Article 50 — transparency disclosures (B4, ADR-049 (c))

Article 50 transparency obligations apply from **2 August 2026**. Two of them bind this
platform, and both are **live at M8** as real machinery in
[`policy_api.saas.disclosure`](../../apps/api/src/policy_api/saas/disclosure.py), tested in
`apps/api/tests/test_disclosure.py`:

## 1. Users are told they interact with an AI system

Any AI surface (Q&A, summary, extraction) presents the canonical interaction notice from
`interaction_disclosure()` before or alongside the AI result. The reader (M6) surfaces it on
the answer panel; the API returns it on AI paths. The notice is version-stamped
(`DISCLOSURE_VERSION`) so a wording change is auditable evidence, not a silent edit.

## 2. AI-generated artifacts are marked as such

- **Answers** — every verified `Answer`, *including an abstention*, is wrapped by
  `mark_answer()` into a `DisclosedAnswer` carrying an `AiDisclosure`
  (`ai_generated = true`, model version, disclosure version). An abstention is an
  AI-produced decision and is not exempt.
- **Exports** — `export_provenance_header()` prepends an AI-generation marker comment and
  keeps the per-row `source_provenance` column (ADR-046), so a CSV/XLSX artifact stays
  marked after it leaves the platform.

## Interaction with grounding & rights

Disclosure is **metadata over** the ADR-015 answer the grounding gate already produced — it
never alters a claim or its L1/L2/L3 verification, and it never widens what a profile
permits. It composes with, rather than substitutes for, the grounding guarantee: an answer
is both *verified against cited sources* and *marked as AI-generated*.

## Scope note

Article 50 is a **transparency** obligation and is distinct from any high-risk-system
classification. This platform's use (discovery/reading assistance over policy literature,
with human-checkable citations and abstention) is assessed as **not** high-risk; that
assessment is revisited if the product's use changes. FedRAMP and other regime decisions are
tracked separately (ADR-049 (d)).
