import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NavBar } from "./NavBar";

describe("NavBar", () => {
  it("shows the wordmark and all four nav destinations", () => {
    render(<NavBar />);

    expect(screen.getByText("Coverage Agent")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /product/i })).toHaveAttribute(
      "href",
      "/#product",
    );
    expect(
      screen.getByRole("link", { name: /how it works/i }),
    ).toHaveAttribute("href", "/#how-it-works");
    expect(screen.getByRole("link", { name: /agent demo/i })).toHaveAttribute(
      "href",
      "/demo",
    );
    expect(screen.getByRole("link", { name: /dashboard/i })).toHaveAttribute(
      "href",
      "/dashboard",
    );
  });

  it("uses a nav landmark so it's reachable by assistive tech", () => {
    render(<NavBar />);
    expect(screen.getByRole("navigation", { name: /primary/i })).toBeInTheDocument();
  });
});
