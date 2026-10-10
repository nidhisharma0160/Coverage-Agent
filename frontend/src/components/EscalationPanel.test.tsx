import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EscalationPanel } from "./EscalationPanel";
import { makeFlaggedCase } from "@/lib/testFixtures";

describe("EscalationPanel", () => {
  it("shows the escalation reason and a non-empty follow-up checklist", () => {
    const escalation = makeFlaggedCase().escalation!;
    render(<EscalationPanel escalation={escalation} />);

    expect(screen.getByText("rep_refused")).toBeInTheDocument();
    expect(
      screen.getByText(/would not continue with an automated caller/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Is the plan active for this patient?"),
    ).toBeInTheDocument();
  });

  it("shows disputed fields when present", () => {
    const escalation = {
      code: "field_mismatch",
      message: "mismatch",
      checklist: ["Confirm with payer."],
      disputed_fields: ["annual_max_remaining"],
      mismatches: [],
    };
    render(<EscalationPanel escalation={escalation} />);

    expect(screen.getByText(/annual_max_remaining/)).toBeInTheDocument();
  });
});
