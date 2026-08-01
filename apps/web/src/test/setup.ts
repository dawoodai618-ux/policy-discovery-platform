import "@testing-library/jest-dom/vitest";
// Type-only side effect: augments Vi.Assertion with `toHaveNoViolations` (the runtime
// module is empty; the matcher itself is registered via expect.extend below).
import "vitest-axe/extend-expect";

import { afterEach, expect, vi } from "vitest";
import { cleanup } from "@testing-library/react";
import * as axeMatchers from "vitest-axe/matchers";

// jest-dom matchers are registered by the import above; add the axe matcher so
// `expect(await axe(node)).toHaveNoViolations()` is available in every test file.
expect.extend(axeMatchers);

// jsdom does not implement layout, so scrollIntoView is undefined; the reader calls it
// when a citation is clicked. Stub it so the highlight logic runs without throwing.
window.HTMLElement.prototype.scrollIntoView = vi.fn();

afterEach(() => {
  cleanup();
});
