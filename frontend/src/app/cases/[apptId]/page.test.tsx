import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import CaseDetailPage from "./page";
import { makeConflictCase, makeFlaggedCase, makeVerifiedCase } from "@/lib/testFixtures";
import { ApiError } from "@/lib/api";

const { fetchCase } = vi.hoisted(() => ({ fetchCase: vi.fn() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, fetchCase };
});
vi.mock("next/navigation", () => ({
  useParams: () => ({ apptId: "DEMO-A-SUCCESS" }),
}));

describe("CaseDetailPage", () => {
  beforeEach(() => {
    fetchCase.mockReset();
  });

  it("shows a loading state before data arrives", () => {
    fetchCase.mockReturnValue(new Promise(() => {}));
    render(<CaseDetailPage />);

    expect(screen.getByRole("status")).toHaveTextContent(/loading case/i);
  });

  it("shows an error state when the case is not found", async () => {
    fetchCase.mockResolvedValue(null);
    render(<CaseDetailPage />);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/no case found/i),
    );
  });

  it("shows an error state when the API is unreachable", async () => {
    fetchCase.mockRejectedValue(new ApiError("Could not reach the API."));
    render(<CaseDetailPage />);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        /could not reach the api/i,
      ),
    );
  });

  describe("a VERIFIED case", () => {
    it("shows the labeled synthetic estimate and verified benefit fields, and no escalation panel", async () => {
      fetchCase.mockResolvedValue(makeVerifiedCase());
      render(<CaseDetailPage />);

      await waitFor(() =>
        expect(screen.getByText("Verified")).toBeInTheDocument(),
      );
      expect(screen.getByText("SYNTHETIC DEMO ESTIMATE")).toBeInTheDocument();
      expect(screen.getByText("$80.00")).toBeInTheDocument();
      expect(screen.getByText("Verified benefit fields")).toBeInTheDocument();
      expect(screen.queryByText("Escalation")).not.toBeInTheDocument();
      expect(screen.getByText("Write-back completed")).toBeInTheDocument();
      expect(screen.getByText("Allowed amount")).toBeInTheDocument();
    });
  });

  describe("a FLAGGED case", () => {
    it("shows the escalation and checklist, and never fabricates a patient estimate", async () => {
      fetchCase.mockResolvedValue(makeFlaggedCase());
      render(<CaseDetailPage />);

      await waitFor(() =>
        expect(screen.getByText("Flagged")).toBeInTheDocument(),
      );
      expect(screen.getByText("Escalation")).toBeInTheDocument();
      expect(screen.getByText("rep_refused")).toBeInTheDocument();
      // The requirement this guards: never display a fabricated verified
      // outcome. A flagged case must show no estimate section at all.
      expect(screen.queryByText("Patient estimate")).not.toBeInTheDocument();
      expect(
        screen.queryByText("Verified benefit fields"),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByText("SYNTHETIC DEMO ESTIMATE"),
      ).not.toBeInTheDocument();
      expect(screen.queryByText("Allowed amount")).not.toBeInTheDocument();
      expect(
        screen.getByText("No practice-management write-back has been recorded for this case."),
      ).toBeInTheDocument();
    });
  });

  describe("a FLAGGED case with a field mismatch (Scenario C)", () => {
    it("shows the disputed field, both values, and the mismatch panel — still no estimate", async () => {
      fetchCase.mockResolvedValue(makeConflictCase());
      render(<CaseDetailPage />);

      await waitFor(() =>
        expect(screen.getByText("Flagged")).toBeInTheDocument(),
      );
      expect(
        screen.getByText("Mismatch detected — human review required"),
      ).toBeInTheDocument();
      expect(screen.getByText("Annual max remaining")).toBeInTheDocument();
      expect(screen.getByText("1000.00")).toBeInTheDocument();
      expect(screen.getByText("1500.0")).toBeInTheDocument();
      expect(screen.queryByText("Patient estimate")).not.toBeInTheDocument();
    });
  });
});
