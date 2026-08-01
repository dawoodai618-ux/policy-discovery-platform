# Compliance & assurance track (ADR-049)

Assurance is treated as an engineered property of the platform, on the same footing as
isolation and grounding — **not** documentation produced the week before a deal. The track
opens at B0 (milestone **M3**) so evidence accrues automatically from controls the platform
already builds, rather than being reconstructed later at 10× the cost.

> **Status: B0 opened (M3, 2026-08-01).** The control→TSC mapping is *started* and the
> data-protection artifacts exist as living templates. Type II observation, the published
> ACR, and the external pen-test land later per the schedule below. These documents are
> **internal working drafts**, not executed agreements or conformance claims.

## Owner

A named compliance owner carries this workstream from B0 (open question — the role exists
in the plan as the librarian/research-support + platform-admin personas; the individual is
a staffing decision for the user). Engineering keeps the control mappings honest as the code
evolves; the owner drives the audit relationship, the subprocessor register, and access
reviews.

## Artifacts in this directory

| File | Purpose | ADR-049 stage |
|---|---|---|
| [`soc2-control-mapping.md`](soc2-control-mapping.md) | Map existing controls to SOC 2 Trust Services Criteria | B0 |
| [`subprocessor-register.md`](subprocessor-register.md) | Every party that processes tenant/licensed content | B0 |
| [`dpa-template.md`](dpa-template.md) | Data Processing Agreement template | B0 |
| [`data-retention-and-deletion.md`](data-retention-and-deletion.md) | Per-tenant retention + deletion policy | B0 |
| [`no-training-on-customer-data.md`](no-training-on-customer-data.md) | No-training commitment | B0 |
| [`accessibility-conformance-report.md`](accessibility-conformance-report.md) | ACR/VPAT against WCAG 2.2 AA, published against the shipped reader | B2 |

## Schedule (from ADR-049)

- **B0 / M3 — foundations (this milestone):** control→TSC mapping started; subprocessor
  register, DPA template, retention/deletion policy, no-training commitment exist.
- **B2 / M6 — accessibility (done, 2026-08-02):** the accessible reading path ships *with*
  the reader (two conformant paths resolving the same anchor); the
  [ACR against **WCAG 2.2 AA**](accessibility-conformance-report.md) is published against the
  shipped reader; **G4 is enforcing** — automated WCAG 2.2 AA checks run as a non-bypassable
  CI gate on every PR. Independent audit + the real PDF.js canvas render remain (toward M8).
- **B4 / M8 — external readiness:** SOC 2 Type II observation window complete; first external
  penetration test; EU AI Act Article 50 disclosures live.
- **FedRAMP/StateRAMP:** explicitly **out of scope** until a named US-federal tenant trigger
  (ADR-049 (d)).
