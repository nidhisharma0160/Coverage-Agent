import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CallSnapshot, CheckSnapshot } from "./HomeSnapshots";

const MANIFEST = {
  lines: [
    { speaker: "SYSTEM", text: "Dialing the insurer." },
    { speaker: "AGENT", text: "Hello, this is an automated assistant." },
    { speaker: "REPRESENTATIVE", text: "Yes, go ahead." },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("CallSnapshot", () => {
  it("loads the recorded call, offers play/pause, and links to the full replay", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve(MANIFEST) }),
    );
    const user = userEvent.setup();
    render(<CallSnapshot />);

    await waitFor(() => expect(screen.getByText("Yes, go ahead.")).toBeInTheDocument());
    expect(screen.getByRole("link", { name: /see the full replay/i })).toHaveAttribute(
      "href",
      "/demo",
    );

    // The control flips between pausing and resuming/playing the call.
    const before = screen.getByRole("button", { name: /call$/i }).textContent;
    await user.click(screen.getByRole("button", { name: /call$/i }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /call$/i }).textContent).not.toBe(before),
    );
  });
});

describe("CheckSnapshot", () => {
  it("summarizes the field check for assistive tech and can replay", async () => {
    render(<CheckSnapshot />);
    expect(screen.getByText(/all five benefit fields the agent reported matched/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Replay check" })).toBeInTheDocument();
  });
});
