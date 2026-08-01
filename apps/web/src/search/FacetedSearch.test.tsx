import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { sampleResults } from "../test/fixtures";
import { FacetedSearch } from "./FacetedSearch";

describe("FacetedSearch", () => {
  it("shows all results initially, each with provenance and rights (F6)", () => {
    render(<FacetedSearch results={sampleResults} />);
    const results = screen.getByRole("list", { name: "" });
    expect(screen.getByText("3 results")).toBeInTheDocument();
    // Rights + provenance render on every result, never filtered away.
    const rightsPanels = screen.getAllByRole("region", { name: "Provenance and rights" });
    expect(rightsPanels).toHaveLength(sampleResults.length);
    expect(within(results).getAllByText("Licence").length).toBe(sampleResults.length);
  });

  it("filters results when a facet value is selected", async () => {
    const user = userEvent.setup();
    render(<FacetedSearch results={sampleResults} />);
    await user.click(screen.getByRole("button", { name: "Health policy (1)" }));
    expect(screen.getByText("1 results")).toBeInTheDocument();
    expect(screen.getByText("Health Financing Review")).toBeInTheDocument();
    expect(screen.queryByText("Fiscal Outlook 2023")).not.toBeInTheDocument();
  });

  it("still shows rights on a filtered result (rights are not a facet)", async () => {
    const user = userEvent.setup();
    render(<FacetedSearch results={sampleResults} />);
    await user.click(screen.getByRole("button", { name: "Health policy (1)" }));
    // The abstract_only, non-derivable doc still shows its full rights posture:
    // both AI-generation and redistribution read "Not permitted".
    expect(screen.getByText("Abstract only")).toBeInTheDocument();
    expect(screen.getAllByText("Not permitted")).toHaveLength(2);
  });

  it("opens a document via the result title", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<FacetedSearch results={sampleResults} onOpen={onOpen} />);
    await user.click(screen.getByRole("button", { name: "Fiscal Outlook 2023" }));
    expect(onOpen).toHaveBeenCalledWith("doc-1");
  });
});
