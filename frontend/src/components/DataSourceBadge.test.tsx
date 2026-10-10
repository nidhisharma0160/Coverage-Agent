import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DataSourceBadge } from "./DataSourceBadge";

describe("DataSourceBadge", () => {
  it("clearly labels synthetic demo data", () => {
    render(<DataSourceBadge dataSource="synthetic_demo" />);
    expect(screen.getByText(/synthetic demo data/i)).toBeInTheDocument();
  });

  it("clearly labels real source data distinctly from synthetic", () => {
    render(<DataSourceBadge dataSource="real_source" />);
    expect(screen.getByText(/real source/i)).toBeInTheDocument();
    expect(screen.queryByText(/synthetic/i)).not.toBeInTheDocument();
  });

  it("never claims a source when none is known", () => {
    render(<DataSourceBadge dataSource={null} />);
    expect(screen.getByText(/unknown source/i)).toBeInTheDocument();
  });
});
