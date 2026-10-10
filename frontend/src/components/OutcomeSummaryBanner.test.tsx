import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { OutcomeSummaryBanner } from "./OutcomeSummaryBanner";
import { makeFlaggedCase, makeVerifiedCase } from "@/lib/testFixtures";

describe("OutcomeSummaryBanner", () => {
  it("VERIFIED: mentions validated benefits, the estimate, and write-back completion", () => {
    render(<OutcomeSummaryBanner record={makeVerifiedCase()} />);

    expect(screen.getByText(/benefits validated/i)).toBeInTheDocument();
    expect(
      screen.getByText(/synthetic patient estimate is available/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/practice-management write-back completed/i),
    ).toBeInTheDocument();
  });

  it("VERIFIED but no write-back recorded: says so explicitly instead of assuming completion", () => {
    render(
      <OutcomeSummaryBanner
        record={makeVerifiedCase({ pm_write_back_completed: false })}
      />,
    );

    expect(
      screen.getByText(/no practice-management write-back has been recorded/i),
    ).toBeInTheDocument();
  });

  it("FLAGGED: states verification was blocked and no write-back occurred", () => {
    render(<OutcomeSummaryBanner record={makeFlaggedCase()} />);

    expect(screen.getByText(/verification blocked/i)).toBeInTheDocument();
    expect(
      screen.getByText(/no patient estimate or financial write-back occurred/i),
    ).toBeInTheDocument();
  });
});
