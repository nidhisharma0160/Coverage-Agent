import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { NavBar } from "./NavBar";

describe("NavBar", () => {
  it("shows the wordmark and all four nav destinations", () => {
    render(<NavBar />);

    expect(screen.getByRole("link", { name: "Coverage Agent" })).toHaveAttribute(
      "href",
      "/",
    );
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

  it("opens and closes the mobile menu with the hamburger button and Escape", async () => {
    const user = userEvent.setup();
    render(<NavBar />);

    const toggle = screen.getByRole("button", { name: "Open menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle);
    expect(screen.getByRole("button", { name: "Close menu" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    // The menu repeats every destination as large tap targets.
    expect(screen.getAllByRole("link", { name: /agent demo/i })).toHaveLength(2);

    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Open menu" })).toHaveFocus();
  });
});
