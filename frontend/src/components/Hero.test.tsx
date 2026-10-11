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

  it("shows a finished case preview with the verified outcome and estimate", () => {
    render(<Hero />);

    expect(screen.getByLabelText("Verified case preview")).toBeInTheDocument();
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByText("All fields matched")).toBeInTheDocument();
    expect(screen.getByText("$80.00")).toBeInTheDocument();
  });
});
