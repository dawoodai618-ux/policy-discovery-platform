/* eslint-disable @typescript-eslint/no-empty-object-type, @typescript-eslint/no-unused-vars */
// Augment vitest's own `Assertion` (v2 resolves matchers through the "vitest" module, not
// only the global Vi namespace) with the axe matcher registered in setup.ts, so
// `expect(await axe(node)).toHaveNoViolations()` type-checks.
import "vitest";
import type { AxeMatchers } from "vitest-axe/matchers";

declare module "vitest" {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  interface Assertion<T = any> extends AxeMatchers {}
  interface AsymmetricMatchersContaining extends AxeMatchers {}
}
