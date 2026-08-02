# SOC 2 control → Trust Services Criteria mapping (started at B0)

This maps controls the platform **already builds for its own reasons** to the SOC 2 Trust
Services Criteria (TSC), so evidence accrues automatically (ADR-049 (a)). It is *started*
at M3, not complete: cells marked ⏳ land with the milestone that builds the control.

Scope at M3: **Security (Common Criteria)** is the primary category; Availability and
Confidentiality are noted where an existing control already speaks to them. Processing
Integrity and Privacy are tracked but largely land B2–B4.

## Common Criteria (CC)

| TSC | Criterion (abbrev.) | Control in this platform | Evidence source | ADR | Status |
|---|---|---|---|---|---|
| **CC6.1** | Logical access — least privilege | Entitlements service computes `(identity × plan) ∩ rights` once; per-path predicate profiles | `apps/api/.../access/entitlements.py`; G2 suite | ADR-022/038 | ✅ M2 |
| **CC6.1** | Logical access — enforcement | Postgres RLS backstop + mandatory predicates (two independent layers) | G1 RLS suite (`test_rls_isolation.py`) | ADR-012/020 | ✅ M2 |
| **CC6.6** | Boundary protection | Sandboxed, network-isolated ingestion of untrusted files | ingestion worker config | ADR-026 | ⏳ M4 |
| **CC6.7** | Data in transit/at rest; residency | Chain E residency table; anchors-not-text in eval + traces | `ARCHITECTURE_PLAN §4.5`; trace tests | ADR-040/048/051 | ◐ started |
| **CC7.1** | Detect — monitoring | AI/RAG + OTel observability; grounding quality as a production SLI | `apps/api/.../observability/` | ADR-033 | ◐ M3 |
| **CC7.2** | Detect — anomalies | G1/G2 suites double as production canaries | ADR-031/033 | ADR-033 | ◐ started |
| **CC7.3/7.4** | Respond — incidents | On-call + runbooks; revocation priority lane; SLA/quota alert channel | `apps/api/.../saas/alerts.py`; ADR-039 | ADR-033/039 | ◐ M8 |
| **CC8.1** | Change management | Non-bypassable release gates (G1–G4) in CI; IaC-provisioned envs; blue/green eval-gated cutover | `.github/workflows/ci.yml` gates job; `policy_eval.gate` | ADR-031/011/019 | ◐ M3 |
| **CC3.2 / CC4.1** | Risk assessment + monitoring | Two-tier eval harness as a measured, gated property | `eval/`; G3 gate | ADR-019/040 | ◐ M3 |
| **CC6.1** | Provisioning / de-provisioning | SCIM provisioning; seat enforcement; immediate deactivation | `apps/api/.../saas/provisioning.py`; `test_provisioning.py` | ADR-021/023 | ◐ M8 |
| **PI1.1** | Processing integrity — outputs | L1+L2/L3 grounding gate; a claim is never rendered before it passes; Art. 50 marking | G3 gate; `saas/disclosure.py` | ADR-015/046/047/049 | ◐ M8 |
| **PI1.1** | Metering integrity | Idempotent usage events; attribution keyed on acting tenant | `saas/metering.py`; `test_metering.py` | ADR-023/038 | ◐ M8 |

## Availability (A) / Confidentiality (C)

| TSC | Criterion | Control | ADR | Status |
|---|---|---|---|---|
| **A1.2** | Recovery / DR | SoR PITR (RPO ≤ 15 min); derived stores DR-by-rebuild (RTO ≤ hours) | ADR-007/033 | ⏳ M8+ |
| **A1.1** | Capacity / abuse control | Quota + rate limits as a gateway abuse/DoS control | ADR-023/026 | ◐ M8 |
| **C1.1** | Confidential-info identification | Per-document rights descriptor; `tenant_scope`/`visibility`/`may_generate_ai` | ADR-003/012 | ✅ M2 |
| **C1.2** | Confidential-info disposal | Per-tenant hard-deletion via physical partitioning | ADR-020 | ◐ shape M2 |

Legend: ✅ built · ◐ started/partial · ⏳ scheduled.

**Next steps (this track):** name the compliance owner; complete the SOC 2 Type II
observation window ([`soc2-type-ii-observation.md`](soc2-type-ii-observation.md)); commission
and resolve the external penetration test
([`penetration-test.md`](penetration-test.md)); attach the CI gate run as automated CC8.1
evidence.
