// G4 — Accessibility gate (enforcing from M6, ADR-049/031). Automated WCAG 2.2 AA checks
// on every shipped surface, in BOTH reading paths. A violation here fails the required web
// CI job and blocks the deploy, exactly like the Python G1/G2/G3 gates. The published ACR
// (docs/compliance/accessibility-conformance-report.md) is written against these surfaces.

import { describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";

import { anchorId } from "./anchor";
import { sampleDocument } from "./test/fixtures";
import { sampleResults } from "./test/fixtures";
import { axeWcag22aa } from "./test/axe";
import { Reader } from "./reader/Reader";
import { AnswerPanel } from "./answer/AnswerPanel";
import { FacetedSearch } from "./search/FacetedSearch";
import { ProvenanceRights } from "./provenance/ProvenanceRights";

const cellId = anchorId({ ...sampleDocument.passages[3].anchor, tableId: "T1", row: 1, col: 1 });

describe("G4 WCAG 2.2 AA — no violations on any shipped surface", () => {
  it("reader — visual overlay path with an active cell highlight", async () => {
    const { container } = render(
      <Reader doc={sampleDocument} activeAnchorId={cellId} defaultMode="visual" />,
    );
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });

  it("reader — accessible text mode with an active cell landmark", async () => {
    const { container } = render(
      <Reader doc={sampleDocument} activeAnchorId={cellId} defaultMode="accessible" />,
    );
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });

  it("answer panel — verified claims with citations and confidence", async () => {
    const { container } = render(
      <AnswerPanel
        answer={{
          abstained: false,
          reason: null,
          claims: [{ text: "The deficit widened.", citationAnchorIds: [cellId], confidence: 0.9 }],
        }}
        onCite={vi.fn()}
      />,
    );
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });

  it("answer panel — abstention state", async () => {
    const { container } = render(
      <AnswerPanel
        answer={{
          abstained: true,
          claims: [],
          reason: "insufficient evidence in the available sources",
        }}
        onCite={vi.fn()}
      />,
    );
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });

  it("faceted search — filters and results with provenance/rights", async () => {
    const { container } = render(<FacetedSearch results={sampleResults} onOpen={vi.fn()} />);
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });

  it("provenance & rights panel (F6)", async () => {
    const r = sampleResults[0];
    const { container } = render(<ProvenanceRights provenance={r.provenance} rights={r.rights} />);
    expect(await axeWcag22aa(container)).toHaveNoViolations();
  });
});
