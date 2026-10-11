import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatsBand } from "./StatsBand";

describe("StatsBand", () => {
  it("shows the four problem-statement figures", () => {
    render(<StatsBand />);

    expect(screen.getByText("75%")).toBeInTheDocument();
    expect(screen.getByText("of checks need a phone call")).toBeInTheDocument();
    expect(screen.getByText("20+")).toBeInTheDocument();
    expect(screen.getByText("a week spent on hold")).toBeInTheDocument();
  });

  it("attributes the figures instead of presenting them as measured", () => {
    render(<StatsBand />);
    expect(
      screen.getByText(/as reported by the practice's coordinator/i),
    ).toBeInTheDocument();
  });
});
