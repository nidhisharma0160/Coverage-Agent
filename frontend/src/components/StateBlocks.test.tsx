import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LoadingState, EmptyState, ErrorState } from "./StateBlocks";

describe("StateBlocks", () => {
  it("LoadingState announces itself to assistive tech", () => {
    render(<LoadingState label="Loading cases…" />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading cases…");
  });

  it("EmptyState shows the provided message", () => {
    render(<EmptyState label="No cases found." />);
    expect(screen.getByText("No cases found.")).toBeInTheDocument();
  });

  it("ErrorState is announced as an alert", () => {
    render(<ErrorState message="Could not reach the API." />);
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not reach the API.",
    );
  });
});
