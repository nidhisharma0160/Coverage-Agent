import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MismatchPanel } from "./MismatchPanel";

describe("MismatchPanel", () => {
  it("renders nothing when there are no mismatches", () => {
    const { container } = render(<MismatchPanel mismatches={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows field, insurer value, model value, and the review-required message", () => {
    render(
      <MismatchPanel
        mismatches={[
          { field: "annual_max_remaining", payer_value: "1000.00", model_value: "1500.0" },
        ]}
      />,
    );

    expect(
      screen.getByText("Mismatch detected — human review required"),
    ).toBeInTheDocument();
    expect(screen.getByText("Annual max remaining")).toBeInTheDocument();
    expect(screen.getByText("1000.00")).toBeInTheDocument();
    expect(screen.getByText("1500.0")).toBeInTheDocument();
  });

  it("never invents a value — a missing side shows 'Not provided', not 0 or blank", () => {
    render(
      <MismatchPanel
        mismatches={[{ field: "coinsurance_percent", payer_value: "0.8", model_value: null }]}
      />,
    );

    expect(screen.getByText("Not provided")).toBeInTheDocument();
    expect(screen.queryByText("0")).not.toBeInTheDocument();
  });

  it("renders a boolean mismatch as Yes/No, never as a raw boolean or number", () => {
    render(
      <MismatchPanel
        mismatches={[{ field: "active", payer_value: true, model_value: false }]}
      />,
    );

    expect(screen.getByText("Yes")).toBeInTheDocument();
    expect(screen.getByText("No")).toBeInTheDocument();
  });

  it("renders every mismatch when more than one field disagrees", () => {
    render(
      <MismatchPanel
        mismatches={[
          { field: "annual_max_remaining", payer_value: "1000.00", model_value: "1500.0" },
          { field: "deductible_remaining", payer_value: "50.00", model_value: "0.00" },
        ]}
      />,
    );

    expect(screen.getByText("Annual max remaining")).toBeInTheDocument();
    expect(screen.getByText("Deductible remaining")).toBeInTheDocument();
  });
});
