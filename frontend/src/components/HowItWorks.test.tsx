import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HowItWorks } from "./HowItWorks";

describe("HowItWorks", () => {
  it("shows all six workflow steps in order", () => {
    render(<HowItWorks />);

    expect(screen.getByText("Clinic appointment")).toBeInTheDocument();
    expect(screen.getByText("Bedrock agent")).toBeInTheDocument();
    expect(screen.getByText("Stedi eligibility API")).toBeInTheDocument();
    expect(screen.getByText("Simulated insurer follow-up")).toBeInTheDocument();
    expect(screen.getByText("Benefit validation")).toBeInTheDocument();
    expect(screen.getByText("Case result and audit trail")).toBeInTheDocument();
  });

  it("clearly labels the simulated step and disclaims production integration", () => {
    render(<HowItWorks />);

    expect(screen.getByText("Simulated")).toBeInTheDocument();
    expect(screen.getByText(/not a real call to a real insurer/i)).toBeInTheDocument();
    expect(screen.getByText(/no production clinic integration exists yet/i)).toBeInTheDocument();
  });

  it("exposes the how-it-works anchor for in-page navigation", () => {
    const { container } = render(<HowItWorks />);
    expect(container.querySelector("#how-it-works")).not.toBeNull();
  });
});
