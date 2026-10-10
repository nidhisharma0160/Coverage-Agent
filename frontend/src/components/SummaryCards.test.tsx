import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SummaryCards } from "./SummaryCards";
import { makeFlaggedCase, makeVerifiedCase, makeConflictCase } from "@/lib/testFixtures";

describe("SummaryCards", () => {
  it("counts total, verified, and flagged correctly", () => {
    render(
      <SummaryCards
        cases={[makeVerifiedCase(), makeFlaggedCase(), makeConflictCase()]}
      />,
    );

    const group = screen.getByRole("group", { name: /case summary/i });
    expect(group).toBeInTheDocument();
    expect(screen.getByText("Total cases").nextSibling).toHaveTextContent("3");
    expect(screen.getByText("Verified").nextSibling).toHaveTextContent("1");
    expect(screen.getByText("Flagged").nextSibling).toHaveTextContent("2");
  });

  it("renders zeros, not blank, for an empty case list", () => {
    render(<SummaryCards cases={[]} />);

    expect(screen.getByText("Total cases").nextSibling).toHaveTextContent("0");
    expect(screen.getByText("Verified").nextSibling).toHaveTextContent("0");
    expect(screen.getByText("Flagged").nextSibling).toHaveTextContent("0");
  });
});
