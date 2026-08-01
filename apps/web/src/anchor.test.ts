import { describe, expect, it } from "vitest";

import { anchorId, isCellAnchor, parseAnchorId, type Anchor } from "./anchor";

const prose: Anchor = {
  manifestationId: "m1",
  parseVersion: 2,
  page: 3,
  charStart: 100,
  charEnd: 240,
  sectionPath: "2.1",
  tableId: null,
  row: null,
  col: null,
};

const cell: Anchor = {
  ...prose,
  tableId: "T1",
  row: 4,
  col: 2,
};

describe("anchorId", () => {
  it("serialises a prose anchor to the canonical id", () => {
    expect(anchorId(prose)).toBe("m1:v2:p3:100-240");
  });

  it("appends table-cell coordinates for a cell anchor (ADR-045)", () => {
    expect(anchorId(cell)).toBe("m1:v2:p3:100-240:tT1:r4:c2");
  });

  it("round-trips through parseAnchorId for both kinds", () => {
    for (const a of [prose, cell]) {
      const parsed = parseAnchorId(anchorId(a));
      expect(parsed).not.toBeNull();
      // sectionPath is not carried in the id, so compare the id-encoded fields only.
      const { sectionPath: _drop, ...encoded } = a;
      expect(parsed).toEqual(encoded);
    }
  });
});

describe("parseAnchorId", () => {
  it("fails closed on a malformed id", () => {
    expect(parseAnchorId("not-an-anchor")).toBeNull();
    expect(parseAnchorId("m1:v2:p3")).toBeNull();
    expect(parseAnchorId("")).toBeNull();
  });
});

describe("isCellAnchor", () => {
  it("distinguishes a cell anchor from a prose anchor", () => {
    expect(isCellAnchor(cell)).toBe(true);
    expect(isCellAnchor(prose)).toBe(false);
  });
});
