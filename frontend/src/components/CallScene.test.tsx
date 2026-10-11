import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CallScene } from "./CallScene";

const TRANSCRIPT = [
  "SYSTEM: Dialing NORTHBAY_UNSUPPORTED to verify benefits.",
  "AGENT: Hello, this is an automated assistant.",
  "REPRESENTATIVE: I'm not comfortable speaking with an automated system.",
];

describe("CallScene", () => {
  it("shows the no-affiliation disclaimer and a fictional carrier on the refusal scene", () => {
    render(
      <CallScene
        transcript={TRANSCRIPT}
        payerId="NORTHBAY_UNSUPPORTED"
        currentLineIndex={null}
        currentSpeaker={null}
        playing={false}
        outcome="refused"
      />,
    );

    expect(
      screen.getByText("Simulated insurers. No affiliation with any carrier."),
    ).toBeInTheDocument();
    expect(screen.getByText("Northbay Dental (NB) rep")).toBeInTheDocument();
    expect(screen.queryByText(/delta dental/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/metlife/i)).not.toBeInTheDocument();
  });

  it("renders each transcript line once, in the accessible transcript", () => {
    render(
      <CallScene
        transcript={TRANSCRIPT}
        payerId="NORTHBAY_UNSUPPORTED"
        currentLineIndex={null}
        currentSpeaker={null}
        playing={false}
        outcome="refused"
      />,
    );

    const transcript = screen.getByRole("group", {
      name: "Accessible call transcript and captions",
    });
    expect(transcript).toHaveTextContent(/I'm not comfortable speaking/);
    expect(screen.getAllByText(/I'm not comfortable speaking/)).toHaveLength(1);
  });
});
