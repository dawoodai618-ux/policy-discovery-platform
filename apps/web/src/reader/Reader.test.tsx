import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { anchorId } from "../anchor";
import { landmarkIdFor, overlayIdFor, resolveAnchor } from "../document";
import { sampleDocument } from "../test/fixtures";
import { AnswerPanel } from "../answer/AnswerPanel";
import { Reader } from "./Reader";

const proseId = anchorId(sampleDocument.passages[1].anchor); // par-1
const cellId = anchorId({ ...sampleDocument.passages[3].anchor, tableId: "T1", row: 1, col: 1 });

describe("Reader — the same anchor highlights in both reading paths", () => {
  it("marks the visual overlay region active for the cited anchor (page view)", () => {
    render(<Reader doc={sampleDocument} activeAnchorId={cellId} defaultMode="visual" />);
    const region = document.getElementById(overlayIdFor(cellId));
    expect(region).not.toBeNull();
    expect(region).toHaveAttribute("aria-current", "location");
    // Cell-level: the highlighted region carries the cell's text, not the whole table.
    expect(region).toHaveTextContent("5.2");
  });

  it("marks the accessible landmark active for the SAME anchor (accessible text)", () => {
    render(<Reader doc={sampleDocument} activeAnchorId={cellId} defaultMode="accessible" />);
    const landmark = document.getElementById(landmarkIdFor(cellId));
    expect(landmark).not.toBeNull();
    expect(landmark).toHaveAttribute("aria-current", "location");
    expect(landmark).toHaveTextContent("5.2");
  });

  it("both paths resolve one anchor id to the same passage and cell", () => {
    const resolved = resolveAnchor(sampleDocument, cellId);
    expect(resolved).not.toBeNull();
    expect(resolved!.passageId).toBe("tbl-1");
    expect(resolved!.visual.overlayId).toBe(overlayIdFor(cellId));
    expect(resolved!.accessible.landmarkId).toBe(landmarkIdFor(cellId));
  });

  it("toggling mode keeps the same passage highlighted (neither path is a fallback)", async () => {
    const user = userEvent.setup();
    render(<Reader doc={sampleDocument} activeAnchorId={proseId} defaultMode="visual" />);
    expect(document.getElementById(overlayIdFor(proseId))).toHaveAttribute(
      "aria-current",
      "location",
    );

    await user.click(screen.getByRole("button", { name: "Accessible text" }));
    const landmark = document.getElementById(landmarkIdFor(proseId));
    expect(landmark).toHaveAttribute("aria-current", "location");
    expect(landmark).toHaveTextContent(sampleDocument.passages[1].text);
  });
});

describe("citation click drives the reader (ADR-025/047)", () => {
  // A minimal harness wiring the answer panel's citation to the reader's active anchor,
  // as the app page does — clicking a citation scroll-highlights the exact passage.
  function Harness() {
    const [active, setActive] = useState<string | null>(null);
    return (
      <>
        <AnswerPanel
          answer={{
            abstained: false,
            reason: null,
            claims: [
              {
                text: "The deficit was 5.2% of GDP.",
                citationAnchorIds: [cellId],
                confidence: 0.9,
              },
            ],
          }}
          onCite={setActive}
        />
        <Reader doc={sampleDocument} activeAnchorId={active} defaultMode="visual" />
      </>
    );
  }

  it("clicking a citation scroll-highlights the exact cell in the reader", async () => {
    const user = userEvent.setup();
    const scrollSpy = vi.spyOn(window.HTMLElement.prototype, "scrollIntoView");
    render(<Harness />);

    // Before any click, nothing is highlighted.
    expect(document.getElementById(overlayIdFor(cellId))).not.toHaveAttribute("aria-current");

    await user.click(screen.getByRole("button", { name: /View cited source 1/ }));

    const region = document.getElementById(overlayIdFor(cellId));
    expect(region).toHaveAttribute("aria-current", "location");
    expect(scrollSpy).toHaveBeenCalled();
  });
});
