import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EstimatePanel } from "./EstimatePanel";
import { makeVerifiedCase } from "@/lib/testFixtures";

describe("EstimatePanel", () => {
  it("always labels a synthetic estimate explicitly", () => {
    const portion = makeVerifiedCase().patient_portion!;
    render(<EstimatePanel portion={portion} />);

    expect(screen.getByText("SYNTHETIC DEMO ESTIMATE")).toBeInTheDocument();
    expect(screen.getByText("$80.00")).toBeInTheDocument();
  });

  it("does not show the synthetic label for a non-synthetic estimate", () => {
    const portion = {
      ...makeVerifiedCase().patient_portion!,
      is_synthetic_estimate: false,
    };
    render(<EstimatePanel portion={portion} />);

    expect(
      screen.queryByText("SYNTHETIC DEMO ESTIMATE"),
    ).not.toBeInTheDocument();
  });
});
