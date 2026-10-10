import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import DashboardPage from "./page";
import { makeFlaggedCase, makeVerifiedCase } from "@/lib/testFixtures";
import { ApiError } from "@/lib/api";

const { fetchCases } = vi.hoisted(() => ({ fetchCases: vi.fn() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, fetchCases };
});

describe("DashboardPage", () => {
  beforeEach(() => {
    fetchCases.mockReset();
  });

  it("shows a loading state before data arrives", () => {
    fetchCases.mockReturnValue(new Promise(() => {})); // never resolves
    render(<DashboardPage />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading cases…");
  });

  it("shows an empty state when there are no cases", async () => {
    fetchCases.mockResolvedValue([]);
    render(<DashboardPage />);

    await waitFor(() =>
      expect(screen.getByText(/no cases found/i)).toBeInTheDocument(),
    );
  });

  it("renders the case list and summary counts once data arrives", async () => {
    fetchCases.mockResolvedValue([makeVerifiedCase(), makeFlaggedCase()]);
    render(<DashboardPage />);

    await waitFor(() =>
      expect(
        screen.getByRole("link", { name: "DEMO-A-SUCCESS" }),
      ).toBeInTheDocument(),
    );
    expect(
      screen.getByRole("link", { name: "DEMO-B-REFUSAL" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("group", { name: /case summary/i })).toBeInTheDocument();
    expect(screen.getByText("Total cases").nextSibling).toHaveTextContent("2");
  });

  it("shows an error state when the API is unreachable", async () => {
    fetchCases.mockRejectedValue(new ApiError("Could not reach the Coverage Agent API."));
    render(<DashboardPage />);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        /could not reach the coverage agent api/i,
      ),
    );
  });

  it("always shows the demo-mode banner and scenario selector", () => {
    fetchCases.mockReturnValue(new Promise(() => {}));
    render(<DashboardPage />);

    expect(screen.getByText(/demo mode/i)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /scenario a/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /scenario b/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /scenario c/i }),
    ).toBeInTheDocument();
  });
});
