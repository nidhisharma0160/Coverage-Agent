import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerifiedBenefitPanel } from "./VerifiedBenefitPanel";
import { makeVerifiedCase } from "@/lib/testFixtures";

describe("VerifiedBenefitPanel", () => {
  it("renders every known field and the evidence source", () => {
    const benefit = makeVerifiedCase().verified_benefit!;
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.getByText(/phone read-back/i)).toBeInTheDocument();
    expect(screen.getAllByText("Yes")).toHaveLength(2); // active + covered
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getByText("$50.00")).toBeInTheDocument();
    expect(screen.getByText("$1000.00")).toBeInTheDocument();
  });

  it("labels an unknown field as Unknown rather than guessing", () => {
    const benefit = { ...makeVerifiedCase().verified_benefit!, copay: null };
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
  });

  it("never presents an unknown copay as zero", () => {
    const benefit = { ...makeVerifiedCase().verified_benefit!, copay: null };
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.queryByText("$0.00")).not.toBeInTheDocument();
    expect(screen.queryByText("$0")).not.toBeInTheDocument();
  });

  it("shows a known, present copay value verbatim rather than Unknown", () => {
    const benefit = { ...makeVerifiedCase().verified_benefit!, copay: "15.00" };
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.getByText("$15.00")).toBeInTheDocument();
  });

  it("renders a genuine 0% coinsurance as 0%, never as Unknown", () => {
    const benefit = {
      ...makeVerifiedCase().verified_benefit!,
      coinsurance_percent: "0",
    };
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.getByText("0%")).toBeInTheDocument();
  });

  it("renders a genuine $0.00 deductible/annual-max/copay, never as Unknown", () => {
    const benefit = {
      ...makeVerifiedCase().verified_benefit!,
      deductible_remaining: "0.00",
      annual_max_remaining: "0.00",
      copay: "0.00",
    };
    render(<VerifiedBenefitPanel benefit={benefit} />);

    expect(screen.getAllByText("$0.00")).toHaveLength(3);
    expect(screen.queryByText("Unknown")).not.toBeInTheDocument();
  });
});
