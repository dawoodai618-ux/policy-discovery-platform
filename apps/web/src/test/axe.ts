import { configureAxe } from "vitest-axe";

// The G4 accessibility gate runs axe-core restricted to the WCAG 2.2 AA rule set (ADR-049):
// WCAG 2.0/2.1 A + AA and the 2.2 AA additions. Best-practice rules (heading-order,
// landmark uniqueness) are intentionally excluded — the gate asserts *conformance*, not
// style. Contrast is reported "incomplete" under jsdom (no layout) rather than failing, so
// it does not produce false violations here; it is covered by the manual ACR review.
export const axeWcag22aa = configureAxe({
  runOnly: {
    type: "tag",
    values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
  },
});
