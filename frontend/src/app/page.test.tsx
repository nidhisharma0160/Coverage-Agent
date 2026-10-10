import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import MarketingHomePage from "./page";

describe("MarketingHomePage", () => {
  it("renders the hero, feature grid, how-it-works, and a final CTA band", () => {
    render(<MarketingHomePage />);

    expect(
      screen.getByRole("heading", {
        name: "Less time on hold. More time for patients.",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Automated eligibility checks"),
    ).toBeInTheDocument();
    expect(screen.getByText("Bedrock agent")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "See it run" })).toBeInTheDocument();
  });

  it("links both CTA bands to the demo and dashboard routes", () => {
    render(<MarketingHomePage />);

    const demoLinks = screen.getAllByRole("link", { name: "Watch Agent Demo" });
    const dashboardLinks = screen.getAllByRole("link", { name: "Explore Dashboard" });
    expect(demoLinks.length).toBeGreaterThanOrEqual(1);
    expect(dashboardLinks.length).toBeGreaterThanOrEqual(1);
    demoLinks.forEach((link) => expect(link).toHaveAttribute("href", "/demo"));
    dashboardLinks.forEach((link) =>
      expect(link).toHaveAttribute("href", "/dashboard"),
    );
  });
});
