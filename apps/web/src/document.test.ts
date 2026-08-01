import { describe, expect, it } from "vitest";

import { anchorId } from "./anchor";
import { buildAnchorIndex, landmarkIdFor, overlayIdFor, resolveAnchor } from "./document";
import { sampleDocument } from "./test/fixtures";

describe("resolveAnchor — one anchor, both reading paths", () => {
  it("resolves a prose citation to the same passage in the visual and accessible paths", () => {
    const id = anchorId(sampleDocument.passages[1].anchor); // par-1
    const resolved = resolveAnchor(sampleDocument, id);
    expect(resolved).not.toBeNull();
    expect(resolved!.passageId).toBe("par-1");
    expect(resolved!.cell).toBeNull();
    // The load-bearing invariant: both paths carry ids derived from the *same* anchor id.
    expect(resolved!.visual.overlayId).toBe(overlayIdFor(id));
    expect(resolved!.accessible.landmarkId).toBe(landmarkIdFor(id));
    expect(resolved!.accessible.text).toBe(sampleDocument.passages[1].text);
  });

  it("resolves a table-cell citation to the same cell in both paths (ADR-045)", () => {
    // The Pakistan · 5.2 cell — anchor is the table passage's base extended with (r1,c1).
    const table = sampleDocument.passages[3];
    const cellId = anchorId({ ...table.anchor, tableId: "T1", row: 1, col: 1 });
    const resolved = resolveAnchor(sampleDocument, cellId);
    expect(resolved).not.toBeNull();
    expect(resolved!.passageId).toBe("tbl-1");
    expect(resolved!.cell).toEqual({ row: 1, col: 1 });
    // Visual highlight is the *cell* bbox, not the whole-table bbox — cell-level highlight.
    expect(resolved!.visual.bbox).toEqual(table.cells![3].bbox);
    expect(resolved!.accessible.text).toBe("5.2");
  });

  it("fails closed on a fabricated / stale anchor id", () => {
    expect(resolveAnchor(sampleDocument, "m9:v1:p1:0-1")).toBeNull();
    expect(resolveAnchor(sampleDocument, "garbage")).toBeNull();
  });
});

describe("buildAnchorIndex", () => {
  it("indexes every whole-table and per-cell anchor", () => {
    const index = buildAnchorIndex(sampleDocument);
    // 3 prose/section passages + 1 whole-table anchor + 4 cell anchors = 8.
    expect(index.size).toBe(8);
  });
});
