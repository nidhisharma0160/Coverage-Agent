import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MotionToggle } from "./MotionToggle";

describe("MotionToggle", () => {
  it("pauses and resumes the enclosing section's looping motion", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <section>
        <MotionToggle />
      </section>,
    );
    const section = container.querySelector("section")!;

    await user.click(screen.getByRole("button", { name: "Pause motion" }));
    expect(section).toHaveAttribute("data-motion", "paused");
    expect(screen.getByRole("button", { name: "Play motion" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    await user.click(screen.getByRole("button", { name: "Play motion" }));
    expect(section).toHaveAttribute("data-motion", "playing");
  });
});
