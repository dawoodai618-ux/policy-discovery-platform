# SOC 2 Type II — observation window (B4, ADR-049 (c))

SOC 2 Type II attests that the controls mapped in
[`soc2-control-mapping.md`](soc2-control-mapping.md) **operated effectively over a period**
(the observation window), not merely that they exist at a point in time. Type II is a
baseline qualification for enterprise/university/government SaaS contracts (ADR-049), so the
clock is started at B4 — deferring it does not delay the cost, only first revenue.

> **Status (M8):** the observation window is **opened** and the evidence-collection
> mechanisms are wired. Completion is a calendar duration (typically 3–12 months of
> continuous operating evidence) plus an external auditor's report — a business/staffing
> deliverable, tracked here, not code.

## Window

| Field | Value |
|---|---|
| Framework | SOC 2 Type II (AICPA TSC 2017, incl. 2022 points of focus) |
| Categories in scope | Security (Common Criteria) + Availability + Confidentiality |
| Processing Integrity | grounding gate (G3) + numeric L3 as PI evidence — see mapping |
| Window opened | _set on audit engagement_ |
| Minimum window | 3 months (short-form) / 6–12 months (full) |
| Owner | _named compliance owner (staffing decision, ADR-049)_ |
| Auditor | _engaged CPA firm_ |

## Evidence that accrues automatically (already built)

These emit operating evidence every day the platform runs, which is what makes a Type II
window cheap rather than a reconstruction exercise (ADR-049):

- **CC6.1 access enforcement** — the G1/G2 suites run on every PR and double as production
  canaries; each CI run is a dated control-operation record (`.github/workflows/ci.yml`).
- **CC8.1 change management** — the four non-bypassable release gates block every deploy
  that regresses isolation, entitlement, eval, or accessibility (ADR-031).
- **CC7.1/7.2 monitoring** — AI/RAG + OTel observability, grounding quality as a production
  SLI, filtered-recall as a production SLI (ADR-033/050).
- **PI (processing integrity)** — the L1+L2/L3 grounding gate (G3 Tier-1/Tier-2) is a
  measured, gated correctness property; a claim is never rendered before it passes.
- **Metering integrity** — idempotent usage events keyed on the acting tenant, with
  attribution-correctness under test (`test_metering.py`, ADR-038).

## Operating duties opened at B4 (ongoing, ADR-033/039)

- **Audit-log retention** per the retention policy
  ([`data-retention-and-deletion.md`](data-retention-and-deletion.md)); tenant-aware.
- **Periodic access reviews** — quarterly review of roles and standing access.
- **Incident response** — on-call + runbooks; the ADR-039 revocation priority lane with a
  monitored SLO and an alert when it exceeds it (`policy_api.saas.alerts.raise_sla_alert`).
- **Change-management records** — CI gate runs attached as CC8.1 evidence.

## What remains (business, not code)

1. Name the compliance owner and engage the auditor.
2. Run the window to its minimum duration with continuous evidence.
3. Remediate any exceptions the auditor raises; obtain the Type II report.
4. FedRAMP/StateRAMP stays **explicitly out of scope** until a named US-federal tenant
   trigger fires (ADR-049 (d)) — recorded so it stops being an unexamined question.
