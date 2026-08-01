import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The reader is a rendered surface, so the M6 tests run in jsdom against real React
// output (Testing-Library) with axe-core WCAG 2.2 AA checks (the G4 web gate, ADR-049).
// The PDF.js coordinate canvas and the Next.js server stay seams (ADR-056); everything
// the milestone must *prove* — anchor→highlight in both paths, facets, rights, and
// accessibility — is exercised here without a browser.
export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
