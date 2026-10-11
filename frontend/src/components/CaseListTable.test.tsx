import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CaseListTable } from "./CaseListTable";
import { makeFlaggedCase, makeVerifiedCase } from "@/lib/testFixtures";

describe("CaseListTable", () => {
  it("renders the required columns for every case", () => {
    render(<CaseListTable cases={[makeVerifiedCase(), makeFlaggedCase()]} />);

    expect(
      screen.getByRole("link", { name: "DEMO-A-SUCCESS" }),
    ).toHaveAttribute("href", "/cases/DEMO-A-SUCCESS");
    expect(screen.getByText("TENVORA_INSURANCE_INCOMPLETE")).toBeInTheDocument();
    expect(screen.getAllByText("D7140").length).toBeGreaterThan(0);
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Flagged")).toBeInTheDocument();
  });

  it("shows a placeholder rather than crashing when payer/procedure are missing", () => {
    const record = makeFlaggedCase({ payer_id: null, procedure_codes: null });
    render(<CaseListTable cases={[record]} />);

    const dashes = screen.getAllByText("-");
    expect(dashes.length).toBeGreaterThanOrEqual(2);
  });
});
