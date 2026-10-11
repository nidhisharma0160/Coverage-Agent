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
    // The dashboard never shows the raw internal payer_id — only the
    // fictional display name (Responsible AI requirement: no real carrier
    // names anywhere in the public demo).
    expect(screen.getByText("Harborview Dental (HD)")).toBeInTheDocument();
    expect(screen.queryByText("HARBORVIEW_INCOMPLETE")).not.toBeInTheDocument();
    expect(screen.getAllByText("D7140").length).toBeGreaterThan(0);
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("Flagged")).toBeInTheDocument();
  });

  it("shows a generic label (never derived from the payer id) when payer is missing, and a placeholder for procedure", () => {
    const record = makeFlaggedCase({ payer_id: null, procedure_codes: null });
    render(<CaseListTable cases={[record]} />);

    expect(screen.getByText("Insurance carrier")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(1);
  });
});
