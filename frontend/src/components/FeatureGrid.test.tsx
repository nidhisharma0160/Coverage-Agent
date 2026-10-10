import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FeatureGrid } from "./FeatureGrid";

describe("FeatureGrid", () => {
  it("renders all six required feature cards", () => {
    render(<FeatureGrid />);

    expect(
      screen.getByText("Automated eligibility checks"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Intelligent follow-up for missing information"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Deterministic benefit validation"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Transparent financial estimates"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Human escalation when verification fails"),
    ).toBeInTheDocument();
    expect(screen.getByText("Complete audit trails")).toBeInTheDocument();
  });

  it("exposes the product anchor for in-page navigation", () => {
    const { container } = render(<FeatureGrid />);
    expect(container.querySelector("#product")).not.toBeNull();
  });
});
