import { describe, expect, it } from "vitest";

import { applyFacets, facetCounts } from "./facets";
import { sampleResults } from "./test/fixtures";

describe("applyFacets", () => {
  it("returns all results for an empty selection", () => {
    expect(applyFacets(sampleResults, {})).toHaveLength(3);
  });

  it("filters on a single taxonomy facet", () => {
    const out = applyFacets(sampleResults, { policyArea: "Economic policy" });
    expect(out.map((r) => r.documentId)).toEqual(["doc-1", "doc-3"]);
  });

  it("intersects multiple facets across taxonomy and structural dimensions", () => {
    const out = applyFacets(sampleResults, {
      policyArea: "Economic policy",
      subArea: "Public finance",
      region: "Pakistan",
    });
    expect(out.map((r) => r.documentId)).toEqual(["doc-1"]);
  });

  it("filters on the organisation structural facet (read off provenance)", () => {
    const out = applyFacets(sampleResults, { organisation: "WHO" });
    expect(out.map((r) => r.documentId)).toEqual(["doc-2"]);
  });
});

describe("facetCounts", () => {
  it("counts results per facet value", () => {
    expect(facetCounts(sampleResults, "policyArea")).toEqual(
      new Map([
        ["Economic policy", 2],
        ["Health policy", 1],
      ]),
    );
    expect(facetCounts(sampleResults, "year")).toEqual(
      new Map([
        ["2023", 2],
        ["2022", 1],
      ]),
    );
  });
});
