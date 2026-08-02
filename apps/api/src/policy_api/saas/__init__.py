"""SaaS hardening — the B4 layer that makes the correct product buyable (M8, Chain D).

Billing/metering, quotas and rate limiting, tenant-private upload GA, SCIM provisioning,
saved searches/alerts, and the EU AI Act Article 50 disclosures — all built as real logic
here, with the managed vendors (Stripe/Metronome meter, WorkOS SCIM, Redis rate-limit
store, the API gateway) as named seams, following the M4-M7 precedent (ADR-058).

The two invariants this package must never break are the ones B4 exists to protect:

* **Attribution keys on the acting tenant** (``billing_tenant_id``), never a document's
  ``tenant_scope`` (ADR-038) — a heavy-AI tenant querying the shared corpus is visible on
  *its own* dashboard, not silently subsidised.
* **Isolation still holds over tenant uploads** — private-upload GA reuses the M2
  mandatory-predicate + RLS guarantees rather than inventing a second, weaker path.
"""
