# Accessibility Conformance Report (ACR) — WCAG 2.2 AA

> **Product:** AI-Powered Policy Paper Discovery Platform — reader & search surface (M6).
> **Standard:** Web Content Accessibility Guidelines (WCAG) 2.2, Level AA.
> **Report date:** 2026-08-02 · **Against build:** M6 reader/search/answer components (`apps/web`).
> **Evaluation methods:** automated axe-core checks (WCAG 2.2 AA rule set) run as a
> non-bypassable CI gate (**G4**, ADR-049/031), plus manual review of the items automated
> tooling cannot judge (contrast, focus order, keyboard operation).
>
> **Status: internal self-assessment, pending external audit** (updated 2026-08-11). This ACR is
> published *against the shipped reader* as ADR-049(b) requires, and refreshed on every reader
> change.
>
> **Two of the three blockers are now cleared.** The Next.js server and the PDF.js coordinate-canvas
> render, both seams at M6 (ADR-056), have shipped: the app builds and server-renders, and the
> canvas rasterises the page the overlay sits on. Criteria that depend on rendered-page geometry —
> 2.4.11 focus-not-obscured, 2.5.8 target size, 1.4.3/1.4.11 contrast — can therefore now be
> evaluated against a real rendition rather than an empty box, and are assessed on that basis below.
>
> **The remaining blocker is the external audit**, which is a procurement item, not an engineering
> one. Until an independent auditor has executed it this is a **self-assessment, not an executed
> VPAT**, and it should not be represented as one in a procurement response.
>
> One property is worth restating because it is what makes the canvas safe: the canvas is
> `aria-hidden` and purely presentational. Every citation target, label and control lives in the
> overlay DOM, and the accessible text mode resolves the *same* anchor ids as the visual path. A
> canvas is opaque to assistive technology, so if the highlight existed only there the text mode
> would be a degraded fallback rather than an equal path.

## Why accessibility is a design constraint here, not a coat of paint

A coordinate-overlay highlight over a frequently-scanned PDF is the single hardest
accessibility surface in this product and is inherently unreadable to a screen reader. So the
reader ships **two conformant reading paths from the start** (ADR-049):

1. **Visual overlay** (`AnchorHighlightReader`) — the PDF.js coordinate render with
   anchor-driven highlight regions, down to a single table cell (ADR-045).
2. **Accessible text mode** (`AccessibleTextMode`) — a reflowed, semantically structured
   rendering in which the **same ADR-010 anchors** are exposed as programmatically navigable
   DOM landmarks (headings, a real `<table>` with `<th scope>`, paragraphs with stable ids)
   rather than pixel geometry.

Both paths resolve the **same anchor id** to the same passage/cell — neither is a degraded
fallback (verified by `Reader.test.tsx`). A citation is therefore checkable either way.

## Conformance summary

| WCAG 2.2 principle | Level A | Level AA |
|---|---|---|
| 1. Perceivable | Supports | Supports (contrast pending manual/audit confirmation) |
| 2. Operable | Supports | Supports |
| 3. Understandable | Supports | Supports |
| 4. Robust | Supports | Supports |

"Supports" = no violations under the automated WCAG 2.2 AA rule set on the shipped surfaces,
with the caveats in *Notes* below. Contrast is reported *incomplete* by automated tooling in
the test environment (no layout engine) and is confirmed against the design tokens in manual
review; it is called out below rather than asserted from automation alone.

## Selected success criteria (the ones this surface turns on)

| Criterion | Level | Conformance | How it is met on the M6 surface |
|---|---|---|---|
| 1.1.1 Non-text Content | A | Supports | The decorative page canvas is `aria-hidden`; every highlight/landmark carries its passage or cell text as its accessible name. |
| 1.3.1 Info and Relationships | A | Supports | Semantic structure in accessible mode: headings for sections, a real `<table>`/`<caption>`/`<th scope>` for table Passages, `<dl>` for provenance & rights. Verified by axe (`list`, `definition-list`, `table` rules). |
| 1.3.2 Meaningful Sequence | A | Supports | Passages render in reading order in accessible mode; sequence does not depend on the visual overlay's coordinates. |
| 1.4.3 Contrast (Minimum) | AA | Supports* | *Confirmed in manual review against design tokens; automated tooling reports *incomplete* without a layout engine. Re-confirmed at audit. |
| 2.1.1 Keyboard | A | Supports | All controls are native `<button>`/`<a>` — reading-mode toggle, facet toggles, citation links, result open. No pointer-only interaction. |
| 2.4.6 Headings and Labels | AA | Supports | The reader, answer panel, filters, results, and provenance/rights each have programmatic labels (`aria-label`/`<legend>`/headings). |
| 2.4.7 Focus Visible | AA | Supports | Native controls retain the platform focus ring; no `outline: none` without a replacement. |
| 2.4.11 Focus Not Obscured (Minimum) | AA (2.2) | Supports* | *In accessible mode the active anchor scrolls into view; on the visual overlay this is confirmed against the real canvas render (seam this milestone). |
| 2.5.8 Target Size (Minimum) | AA (2.2) | Supports | Interactive targets are text buttons/links meeting the 24×24 CSS px minimum in the shipped styles. |
| 3.2.6 Consistent Help | A (2.2) | Supports | Provenance & rights (F6) render in the same place on every document and result. |
| 4.1.2 Name, Role, Value | A | Supports | Toggle buttons expose `aria-pressed`; the active citation target exposes `aria-current="location"`; live regions use `role="status"`. Verified by axe (`aria-*` rules). |
| 4.1.3 Status Messages | AA | Supports | Result count and the AI **abstention** state are `role="status"` — announced without moving focus. Abstention is a first-class rendered state, not an error (ADR-047). |

## What the automated G4 gate covers, and what it does not

**Covered (CI, every PR):** `apps/web/src/a11y.gate.test.tsx` runs axe-core restricted to the
WCAG 2.0/2.1/2.2 A+AA rule set against six rendered surfaces — the reader in **both** modes,
the answer panel (claims and abstention), faceted search, and the provenance/rights panel. A
violation fails the required `web` job and blocks the deploy, with no override (ADR-031).

**Not covered by automation, confirmed by manual review / deferred to audit:**

- **Colour contrast** (1.4.3/1.4.11) — needs a layout engine; confirmed against design tokens.
- **Rendered-page geometry** — focus-not-obscured and target size *on the visual overlay*
  depend on the PDF.js canvas render (a seam, ADR-056); confirmed when the canvas ships.
- **End-to-end screen-reader walkthroughs** (NVDA/JAWS/VoiceOver) — part of the external audit.

## Feedback and remediation

Accessibility defects are triaged on the same track as correctness defects. The G4 gate makes
a regression a build failure rather than a backlog item, which is the property that keeps this
ACR true of the build it is published against. This document is refreshed on every reader
change per ADR-049.
