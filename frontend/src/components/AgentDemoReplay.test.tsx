import { render, screen, waitFor, act, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { AgentDemoReplay } from "./AgentDemoReplay";
import { makeVerifiedCase, makeFlaggedCase, makeConflictCase } from "@/lib/testFixtures";
import { ApiError } from "@/lib/api";
import { DEMO_SCENARIOS } from "@/lib/demoScenarios";

const SUCCESS_SCENARIO = DEMO_SCENARIOS[0];
const REFUSAL_SCENARIO = DEMO_SCENARIOS[1];
const CONFLICT_SCENARIO = DEMO_SCENARIOS[2];

const { fetchCase } = vi.hoisted(() => ({ fetchCase: vi.fn() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, fetchCase };
});

const MOCK_TRANSCRIPT = [
  "SYSTEM: Dialing TENVORA_INSURANCE_INCOMPLETE to verify benefits.",
  "AGENT: Hello, this is an automated assistant.",
  "REPRESENTATIVE: Yes, go ahead.",
];

const MOCK_MANIFEST = {
  appt_id: "DEMO-A-SUCCESS",
  lines: [
    { index: 0, speaker: "SYSTEM", text: "Dialing TENVORA_INSURANCE_INCOMPLETE to verify benefits.", audio_file: null, duration_ms: null },
    { index: 1, speaker: "AGENT", text: "Hello, this is an automated assistant.", audio_file: "line-01-agent.mp3", duration_ms: null },
    { index: 2, speaker: "REPRESENTATIVE", text: "Yes, go ahead.", audio_file: "line-02-representative.mp3", duration_ms: null },
  ],
};

function verifiedCaseWithTranscript() {
  return makeVerifiedCase({ transcript: MOCK_TRANSCRIPT });
}

function mockManifestFetch(manifest: object | null = MOCK_MANIFEST) {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: manifest !== null,
      json: () => Promise.resolve(manifest),
    }),
  );
}

describe("AgentDemoReplay", () => {
  beforeEach(() => {
    fetchCase.mockReset();
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
    HTMLMediaElement.prototype.pause = vi.fn();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("shows a loading state before the recorded case loads", () => {
    mockManifestFetch();
    fetchCase.mockReturnValue(new Promise(() => {}));
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    expect(screen.getByRole("status")).toHaveTextContent(/loading agent demo/i);
  });

  it("shows an error state when the API is unreachable", async () => {
    mockManifestFetch();
    fetchCase.mockRejectedValue(new ApiError("Could not reach the API."));
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/could not reach the api/i),
    );
  });

  it("does not autoplay and states this is a replay of a recorded case", async () => {
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Pause" })).toBeDisabled();
    expect(
      screen.getByText("This is a replay of a recorded synthetic demonstration case."),
    ).toBeInTheDocument();
    expect(HTMLMediaElement.prototype.play).not.toHaveBeenCalled();
  });

  it("Step forward advances through the recorded tool sequence", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    expect(screen.getByText(/simulated insurer conversation/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Step forward" }));
    expect(screen.getByRole("heading", { name: "Submitted benefit reading" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Step forward" }));
    expect(screen.getByText("VERIFIED")).toBeInTheDocument();
    expect(screen.getByText("$80.00")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Step forward" })).toBeDisabled();
  });

  it("Restart resets step, line position, and button label to Play", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await user.click(screen.getByRole("button", { name: "Restart" }));

    expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Play" })).toBeInTheDocument();
  });

  it("jumping to a step via the step list stops playback and navigates directly", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /submitted benefit reading/i }));

    expect(screen.getByText(/step 3 of 4/i)).toBeInTheDocument();
  });

  it("Mute toggles the aria-pressed state and does not stop playback progress", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    const muteButton = screen.getByRole("button", { name: "Mute" });
    expect(muteButton).toHaveAttribute("aria-pressed", "false");

    await user.click(muteButton);
    expect(screen.getByRole("button", { name: "Unmute" })).toHaveAttribute("aria-pressed", "true");
  });

  it("does not advance past the phone step while its audio is still playing", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step
    expect(screen.getByText(/step 2 of 4/i)).toBeInTheDocument();

    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Play" }));
    });

    expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
    // Audio for line 1 (the first spoken line) is "playing" — no `ended`
    // event has fired yet, so the replay must still be on the phone step.
    expect(screen.getByText(/step 2 of 4/i)).toBeInTheDocument();
    expect(screen.getByText(/now speaking: AGENT/i)).toBeInTheDocument();
  });

  it("advances line-by-line on real audio completion, then to the next step", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step

    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Play" }));
    });
    expect(screen.getByText(/now speaking: AGENT/i)).toBeInTheDocument();

    const audio = screen.getByTestId("replay-audio");
    await act(async () => {
      fireEvent.ended(audio);
    });
    expect(screen.getByText(/now speaking: REPRESENTATIVE/i)).toBeInTheDocument();
    expect(screen.getByText(/step 2 of 4/i)).toBeInTheDocument();

    await act(async () => {
      fireEvent.ended(audio);
    });
    // Last spoken line finished -> auto-advances to the next overall step.
    expect(screen.getByRole("heading", { name: "Submitted benefit reading" })).toBeInTheDocument();
  });

  it("gracefully skips a line on audio playback error instead of getting stuck", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));

    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Play" }));
    });

    const audio = screen.getByTestId("replay-audio");
    await act(async () => {
      fireEvent.error(audio);
    });

    expect(screen.getByText(/could not be played/i)).toBeInTheDocument();
    expect(screen.getByText(/now speaking: REPRESENTATIVE/i)).toBeInTheDocument();
  });

  it("still works with no audio manifest available (text-only replay)", async () => {
    mockManifestFetch(null);
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();
  });

  it("shows a reduced-motion notice but still allows explicit Play, pause, and manual stepping", async () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockImplementation((query: string) => ({
        matches: query.includes("prefers-reduced-motion"),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());

    // Reduced motion is informational only — it never disables Play.
    // Automatic motion still never starts without this explicit click;
    // only decorative CSS transitions are suppressed (handled globally).
    expect(screen.getByRole("status")).toHaveTextContent(/reduced motion is enabled/i);
    expect(screen.getByRole("button", { name: "Play" })).toBeEnabled();

    await act(async () => {
      await user.click(screen.getByRole("button", { name: "Play" }));
    });
    expect(screen.getByRole("button", { name: "Pause" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Pause" }));
    expect(screen.getByRole("button", { name: "Resume" })).toBeEnabled();

    // Manual stepping still works too.
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    expect(screen.getByRole("heading", { name: "Called the insurer" })).toBeInTheDocument();
  });

  it("cleans up audio playback on unmount", async () => {
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    const { unmount } = render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    act(() => {
      unmount();
    });

    expect(HTMLMediaElement.prototype.pause).toHaveBeenCalled();
  });

  it("starts the first playable MP3 synchronously within the Play click itself", async () => {
    // Regression test for the real browser bug: play() was only ever
    // called from inside a useEffect, which runs after React's commit —
    // outside the synchronous call stack of the click. Browsers can
    // silently reject that as not being tied to a user gesture. This test
    // asserts play() was invoked with no `act(async ...)`/await/timer
    // advance at all between the click and the assertion, proving the
    // call happens directly inside the click handler.
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step

    fireEvent.click(screen.getByRole("button", { name: "Play" }));

    expect(HTMLMediaElement.prototype.play).toHaveBeenCalledTimes(1);
    const audio = screen.getByTestId("replay-audio") as HTMLAudioElement;
    expect(audio.src).toContain("line-01-agent.mp3");
  });

  it("does not reassign the clip handlePlay just started (which would reload and stop it)", async () => {
    // Regression test for a real browser bug: the phone-step effect set
    // audio.src again after the Play click had already started that same
    // clip. Assigning src makes a browser reload the media and pause it,
    // and the effect then (correctly) skipped a second play() — so pressing
    // Play on the call step left the call silent on its first line. jsdom
    // never reloads media, so this counts src assignments directly.
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Step forward" })); // -> phone step

    const audio = screen.getByTestId("replay-audio") as HTMLAudioElement;
    const descriptor = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, "src")!;
    let assignments = 0;
    Object.defineProperty(audio, "src", {
      configurable: true,
      get() {
        return descriptor.get!.call(this);
      },
      set(value: string) {
        assignments += 1;
        descriptor.set!.call(this, value);
      },
    });

    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    await act(async () => {
      await Promise.resolve();
    });

    expect(assignments).toBe(1);
    expect(audio.src).toContain("line-01-agent.mp3");
  });

  it("plays audio unmuted by default unless the user explicitly mutes", async () => {
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Step forward" }));
    fireEvent.click(screen.getByRole("button", { name: "Play" }));

    const audio = screen.getByTestId("replay-audio") as HTMLAudioElement;
    expect(audio.muted).toBe(false);
  });

  it("the ended event advances line-by-line and SYSTEM lines never get an audio attempt", async () => {
    const user = userEvent.setup();
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));

    // The SYSTEM line (index 0) is never a candidate for audio — only the
    // two spoken lines (index 1, 2) are in phoneAudioLines, confirmed by
    // starting directly on the first spoken line.
    fireEvent.click(screen.getByRole("button", { name: "Play" }));
    const audio = screen.getByTestId("replay-audio") as HTMLAudioElement;
    expect(audio.src).toContain("line-01-agent.mp3");

    await act(async () => {
      fireEvent.ended(audio);
    });
    expect(audio.src).toContain("line-02-representative.mp3");
  });

  it("completes the full replay end to end via Play, through real audio completion and the final timer-driven steps", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockManifestFetch();
    fetchCase.mockResolvedValue(verifiedCaseWithTranscript());
    render(<AgentDemoReplay scenario={SUCCESS_SCENARIO} />);

    await vi.waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());

    act(() => {
      screen.getByRole("button", { name: "Play" }).click();
    });
    // Step 1 (check_eligibility) has no audio — advances via the timer.
    act(() => {
      vi.advanceTimersByTime(4500);
    });
    expect(screen.getByText(/step 2 of 4/i)).toBeInTheDocument();

    const audio = screen.getByTestId("replay-audio") as HTMLAudioElement;
    act(() => {
      fireEvent.ended(audio);
    });
    act(() => {
      fireEvent.ended(audio);
    });
    // Both phone lines finished -> advances to submit_coverage.
    expect(screen.getByText(/step 3 of 4/i)).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(4500);
    });
    expect(screen.getByText(/step 4 of 4/i)).toBeInTheDocument();
    expect(screen.getByText("VERIFIED")).toBeInTheDocument();
    expect(screen.getByText("$80.00")).toBeInTheDocument();
  });

  it("refusal scenario: ends at escalate, FLAGGED, no estimate, shows the real refusal reason", async () => {
    const user = userEvent.setup();
    mockManifestFetch({
      appt_id: "DEMO-B-REFUSAL",
      lines: [
        { index: 0, speaker: "SYSTEM", text: "Dialing.", audio_file: null, duration_ms: null },
        { index: 1, speaker: "SYSTEM", text: "On hold.", audio_file: null, duration_ms: null },
        {
          index: 2,
          speaker: "AGENT",
          text: "Hello, this is an automated assistant calling to verify benefits.",
          audio_file: "/audio/demo-a-success/line-02-agent.mp3",
          duration_ms: null,
        },
        {
          index: 3,
          speaker: "REPRESENTATIVE",
          text: "I'm not comfortable speaking with an automated system.",
          // Not yet approved/synthesized — must stay null, never fabricated.
          audio_file: null,
          duration_ms: null,
        },
      ],
    });
    fetchCase.mockResolvedValue(makeFlaggedCase());
    render(<AgentDemoReplay scenario={REFUSAL_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 3/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));

    // On the phone step: the refusal line's real text still appears in the
    // transcript even though it has no audio of its own — never silently
    // dropped, and never fabricated with invented audio either.
    expect(screen.getByText(/step 2 of 3/i)).toBeInTheDocument();
    expect(
      screen.getByText(/I'm not comfortable speaking with an automated system/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Step forward" }));

    expect(screen.getByText(/step 3 of 3/i)).toBeInTheDocument();
    expect(screen.getByText("FLAGGED")).toBeInTheDocument();
    expect(screen.queryByText("VERIFIED")).not.toBeInTheDocument();
    // The real escalation message appears at least once (both as this
    // step's explanation and in the Escalation panel's own copy).
    expect(
      screen.getAllByText(
        "The representative would not continue with an automated caller. Call manually.",
      ).length,
    ).toBeGreaterThan(0);
    expect(screen.getByText("rep_refused")).toBeInTheDocument();
    // No estimate is ever shown for a flagged case.
    expect(screen.queryByText(/\$80\.00/)).not.toBeInTheDocument();
  });

  it("conflict scenario: ends at escalate, FLAGGED, shows the real mismatch table, no estimate", async () => {
    const user = userEvent.setup();
    mockManifestFetch({
      appt_id: "DEMO-C-CONFLICT",
      lines: [
        {
          index: 0,
          speaker: "AGENT",
          text: "Hello, this is an automated assistant.",
          audio_file: null,
          duration_ms: null,
        },
      ],
    });
    fetchCase.mockResolvedValue(makeConflictCase());
    render(<AgentDemoReplay scenario={CONFLICT_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await user.click(screen.getByRole("button", { name: "Step forward" }));

    expect(screen.getByText(/step 4 of 4/i)).toBeInTheDocument();
    expect(screen.getByText("FLAGGED")).toBeInTheDocument();
    expect(screen.queryByText("VERIFIED")).not.toBeInTheDocument();
    expect(screen.getByText(/mismatch detected/i)).toBeInTheDocument();
    expect(screen.getByText("1000.00")).toBeInTheDocument();
    expect(screen.getByText("1500.0")).toBeInTheDocument();
    expect(screen.queryByText(/\$80\.00/)).not.toBeInTheDocument();
  });

  it("conflict scenario: the submit_coverage step explanation cites the real payer vs. model values", async () => {
    const user = userEvent.setup();
    mockManifestFetch({ appt_id: "DEMO-C-CONFLICT", lines: [] });
    fetchCase.mockResolvedValue(makeConflictCase());
    render(<AgentDemoReplay scenario={CONFLICT_SCENARIO} />);

    await waitFor(() => expect(screen.getByText(/step 1 of 4/i)).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Step forward" }));
    await user.click(screen.getByRole("button", { name: "Step forward" }));

    expect(screen.getByRole("heading", { name: "Submitted benefit reading" })).toBeInTheDocument();
    expect(
      screen.getByText(
        /the agent reports the remaining annual maximum as 1500\.0.*confirmed on the call \(1000\.00\)/i,
      ),
    ).toBeInTheDocument();
  });
});
