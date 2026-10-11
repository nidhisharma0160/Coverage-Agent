import { render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import AgentDemoPage from "./page";
import { makeVerifiedCase, makeFlaggedCase, makeConflictCase } from "@/lib/testFixtures";
import type { CaseRecord } from "@/lib/types";

const { fetchCase } = vi.hoisted(() => ({ fetchCase: vi.fn() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, fetchCase };
});

const CASES_BY_APPT_ID: Record<string, CaseRecord> = {
  "DEMO-A-SUCCESS": makeVerifiedCase(),
  "DEMO-B-REFUSAL": makeFlaggedCase(),
  "DEMO-C-CONFLICT": makeConflictCase(),
};

describe("AgentDemoPage", () => {
  beforeEach(() => {
    fetchCase.mockReset();
    fetchCase.mockImplementation((apptId: string) =>
      Promise.resolve(CASES_BY_APPT_ID[apptId] ?? null),
    );
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
    HTMLMediaElement.prototype.pause = vi.fn();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the page heading, all three scenario tabs, and the default (success) replay", async () => {
    render(<AgentDemoPage />);

    expect(screen.getByRole("heading", { name: "Agent demo" })).toBeInTheDocument();
    expect(
      screen.getByText(/none of this is a new live agent, stedi, or bedrock invocation/i),
    ).toBeInTheDocument();

    const tablist = screen.getByRole("tablist", { name: /demo scenario/i });
    expect(tablist).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /successful verification/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: /insurer refusal/i })).toHaveAttribute(
      "aria-selected",
      "false",
    );
    expect(screen.getByRole("tab", { name: /conflicting benefits/i })).toHaveAttribute(
      "aria-selected",
      "false",
    );

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    expect(fetchCase).toHaveBeenCalledWith("DEMO-A-SUCCESS");
  });

  it("switching scenarios fetches the new case, resets the replay step, and stops prior audio", async () => {
    const user = userEvent.setup();
    render(<AgentDemoPage />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());

    // Advance the success scenario a couple of steps and start playback,
    // so there is real in-flight state/audio to verify gets torn down.
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Play" }));
    });

    await user.click(screen.getByRole("tab", { name: /insurer refusal/i }));

    expect(fetchCase).toHaveBeenCalledWith("DEMO-B-REFUSAL");
    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
    expect(screen.getByRole("tab", { name: /insurer refusal/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    // A fresh replay of the new scenario: back at step 1, Play (not
    // Resume/Pause-enabled) — none of the old scenario's progress leaks in.
    await waitFor(() => expect(screen.getByText(/step 1 of 3/i)).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Pause" })).toBeDisabled();
  });

  it("switching to the conflict scenario shows its own short explanation and case id", async () => {
    const user = userEvent.setup();
    render(<AgentDemoPage />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("tab", { name: /conflicting benefits/i }));

    expect(fetchCase).toHaveBeenCalledWith("DEMO-C-CONFLICT");
    expect(screen.getByText(/confirmed a \$1,000\.00 remaining annual maximum/i)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
  });

  it("never renders a real carrier name on any of the three scenarios (Responsible AI)", async () => {
    const user = userEvent.setup();
    const realCarrierNames = /metlife|delta dental|cigna|aetna|guardian|ameritas|anthem|united ?healthcare/i;
    render(<AgentDemoPage />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    expect(document.body.textContent).not.toMatch(realCarrierNames);
    await user.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step
    expect(screen.getByText("Calling: Harborview Dental (HD)")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(realCarrierNames);

    await user.click(screen.getByRole("tab", { name: /insurer refusal/i }));
    await waitFor(() => expect(screen.getByText(/step 1 of 3/i)).toBeInTheDocument());
    expect(document.body.textContent).not.toMatch(realCarrierNames);
    await user.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step
    expect(screen.getByText("Calling: Northbay Dental (NB)")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(realCarrierNames);

    await user.click(screen.getByRole("tab", { name: /conflicting benefits/i }));
    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    expect(document.body.textContent).not.toMatch(realCarrierNames);
  });
});
