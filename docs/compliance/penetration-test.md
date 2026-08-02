# External penetration test — scope & findings register (B4, ADR-026/034/049)

The first external penetration test runs at B4, before external tenants onboard (ADR-034),
and its findings must be **resolved** as a done-criterion of M8 (IMPLEMENTATION_PLAN M8).
This document fixes the scope and is the standing register the resolution is tracked in.

> **Status (M8):** scope defined and the register stood up. Commissioning the test and
> resolving its findings is a business/vendor deliverable (an external firm, a real
> environment) — tracked here, not code. The test targets the deployed seams (gateway,
> SSE/FastAPI transport, upload path) that this milestone built the *logic* for.

## Scope

| Area | What is tested | Anchored by |
|---|---|---|
| Tenant isolation | Cross-tenant access over API, retrieval, cache, and **tenant uploads** | G1 suite; `test_upload_isolation.py`; ADR-020/048 |
| Entitlement bypass | `ai_generate`/`extract` over readable-but-non-derivable content; plan escalation | G2 suite; ADR-022/038 |
| AI/LLM surface | Prompt injection via ingested content + AI output; cache poisoning; semantic-cache cross-tenant match | OWASP LLM Top 10; ADR-019/026/048 |
| AuthN/Session | SSO/SCIM flows, session fixation, token replay, de-provisioning latency | ADR-021; `test_provisioning.py` |
| Upload trust boundary | Malicious file handling, active-content stripping, AV, sandbox escape | ADR-026 (ingest seam) |
| Abuse / DoS | Quota + rate-limit enforcement as a gateway control | `test_quota_enforcement.py`; ADR-023/026 |
| Web/API (OWASP) | ASVS-aligned web + API review; safe output handling (XSS from AI/ingested content) | ADR-026 |

## Cadence (ADR-026)

- OWASP-LLM + ASVS review **before each external-tenant GA** and at least annually.
- Re-test after any change to an isolation, entitlement, or trust-boundary control.

## Findings register

| ID | Date | Severity | Area | Finding | Status | Resolution / evidence |
|---|---|---|---|---|---|---|
| _—_ | _—_ | _—_ | _—_ | _(populated by the engagement)_ | _—_ | _—_ |

**Done-criterion (M8):** every Critical/High finding is resolved (fix + regression test) and
every Medium is resolved or has an accepted, dated risk decision, before an external tenant
is onboarded.
