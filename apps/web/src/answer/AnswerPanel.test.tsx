import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { Answer } from "../answer";
import { AnswerPanel } from "./AnswerPanel";

const answer: Answer = {
  abstained: false,
  reason: null,
  claims: [
    {
      text: "The fiscal deficit widened.",
      citationAnchorIds: ["m1:v1:p1:21-71"],
      confidence: 0.92,
    },
    { text: "Revenue growth lagged.", citationAnchorIds: ["m1:v1:p1:72-127"], confidence: 0.7 },
  ],
};

describe("AnswerPanel", () => {
  it("renders each verified claim with surfaced confidence", () => {
    render(<AnswerPanel answer={answer} onCite={vi.fn()} />);
    expect(screen.getByText("The fiscal deficit widened.")).toBeInTheDocument();
    // Confidence is surfaced as a legible band (from the gate, not a rerank score).
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Medium")).toBeInTheDocument();
  });

  it("calls onCite with the anchor id when a citation is clicked", async () => {
    const user = userEvent.setup();
    const onCite = vi.fn();
    render(<AnswerPanel answer={answer} onCite={onCite} />);
    await user.click(screen.getAllByRole("button", { name: /View cited source 1/ })[0]);
    expect(onCite).toHaveBeenCalledWith("m1:v1:p1:21-71");
  });

  it("renders abstention as a first-class status state, not an error", () => {
    render(
      <AnswerPanel
        answer={{
          abstained: true,
          claims: [],
          reason: "insufficient evidence in the available sources",
        }}
        onCite={vi.fn()}
      />,
    );
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("insufficient evidence in the available sources");
  });
});
