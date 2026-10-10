import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "./StatusBadge";

describe("StatusBadge", () => {
  it("renders a readable label for verified", () => {
    render(<StatusBadge status="verified" />);
    expect(screen.getByText("Verified")).toBeInTheDocument();
  });

  it("renders a readable label for flagged", () => {
    render(<StatusBadge status="flagged" />);
    expect(screen.getByText("Flagged")).toBeInTheDocument();
  });

  it("renders a readable label for in_progress", () => {
    render(<StatusBadge status="in_progress" />);
    expect(screen.getByText("In progress")).toBeInTheDocument();
  });
});
