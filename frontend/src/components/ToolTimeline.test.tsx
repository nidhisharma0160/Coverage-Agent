import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ToolTimeline } from "./ToolTimeline";
import type { ToolCallRecord } from "@/lib/types";

const TRACE: ToolCallRecord[] = [
  {
    tool: "check_eligibility",
    turn: 1,
    outcome_summary: "check_eligibility -> ok",
    timestamp: "2026-10-09T00:00:00Z",
  },
  {
    tool: "submit_coverage",
    turn: 2,
    outcome_summary: "submit_coverage -> REJECTED annual_max_remaining: payer=1000.00 model=1500.0",
    timestamp: "2026-10-09T00:00:01Z",
  },
  {
    tool: "escalate",
    turn: 3,
    outcome_summary: "escalate -> field_mismatch",
    timestamp: "2026-10-09T00:00:02Z",
  },
];

describe("ToolTimeline", () => {
  it("shows friendly action names instead of raw tool identifiers", () => {
    render(<ToolTimeline trace={TRACE} plannerSource="offline_scripted" />);

    expect(screen.getByText("Checked electronic eligibility")).toBeInTheDocument();
    expect(screen.getByText("Submitted benefit reading")).toBeInTheDocument();
    expect(screen.getByText("Escalated to human review")).toBeInTheDocument();
  });

  it("shows a success/rejected/escalated indicator per turn", () => {
    render(<ToolTimeline trace={TRACE} plannerSource="offline_scripted" />);

    expect(screen.getByText("Success")).toBeInTheDocument();
    expect(screen.getByText("Rejected")).toBeInTheDocument();
    expect(screen.getByText("Escalated")).toBeInTheDocument();
  });

  it("preserves the original tool name and raw outcome text in an expandable section", () => {
    render(<ToolTimeline trace={TRACE} plannerSource="offline_scripted" />);

    const details = screen.getAllByText("Technical details");
    expect(details.length).toBe(TRACE.length);
    expect(
      screen.getByText(
        "submit_coverage -> REJECTED annual_max_remaining: payer=1000.00 model=1500.0",
      ),
    ).toBeInTheDocument();
  });

  it("labels a Bedrock-driven case as a live model decision", () => {
    render(<ToolTimeline trace={TRACE} plannerSource="bedrock" />);

    expect(
      screen.getByText("Live Amazon Bedrock decision"),
    ).toBeInTheDocument();
  });

  it("labels an offline/scripted-driven case distinctly from Bedrock", () => {
    render(<ToolTimeline trace={TRACE} plannerSource="offline_scripted" />);

    expect(screen.getByText("Scripted / offline planner")).toBeInTheDocument();
    expect(
      screen.queryByText("Live Amazon Bedrock decision"),
    ).not.toBeInTheDocument();
  });

  it("handles an unknown planner source without crashing", () => {
    render(<ToolTimeline trace={TRACE} plannerSource={null} />);
    expect(screen.getByText("Unknown planner")).toBeInTheDocument();
  });

  it("shows a message rather than an empty list when there is no trace", () => {
    render(<ToolTimeline trace={[]} plannerSource="offline_scripted" />);
    expect(
      screen.getByText("No tool calls were recorded for this case."),
    ).toBeInTheDocument();
  });
});
