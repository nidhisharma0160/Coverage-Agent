import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Hero } from "./Hero";

describe("Hero", () => {
  it("shows the exact headline, supporting text, and both CTAs", () => {
    render(<Hero />);

    expect(
      screen.getByRole("heading", {
        name: "Less time on hold. More time for patients.",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/meet your ai insurance verification assistant/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Watch Agent Demo" }),
    ).toHaveAttribute("href", "/demo");
    expect(
      screen.getByRole("link", { name: "Explore Dashboard" }),
    ).toHaveAttribute("href", "/dashboard");
  });

  it("labels the preview as illustrative, never a real patient quote", () => {
    render(<Hero />);

    expect(screen.getByText(/illustrative/i)).toBeInTheDocument();
    expect(screen.getByText(/synthetic demo/i)).toBeInTheDocument();
  });
});
