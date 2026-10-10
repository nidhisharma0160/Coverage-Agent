import type { ToolCallRecord } from "./types";

export function findTraceEntry(
  trace: ToolCallRecord[],
  tool: string,
): ToolCallRecord | undefined {
  return trace.find((entry) => entry.tool === tool);
}

export type OutcomeKind = "success" | "rejected" | "escalated" | "neutral";

// Display-only classification of outcome_summary's known, fixed set of
// suffixes (agent.py always writes one of these exact patterns — see
// agent.py's _check_eligibility/_phone_insurer/_submit_coverage/
// _write_record/_escalate and check_tool_call_guard's "guard_rejected"
// summaries). This picks an icon/color only — it never extracts a dollar
// value or any other data from the string.
export function classifyOutcome(outcomeSummary: string): OutcomeKind {
  const lower = outcomeSummary.toLowerCase();
  if (
    lower.includes("guard_rejected") ||
    lower.includes("rejected") ||
    lower.includes("-> failed")
  ) {
    return "rejected";
  }
  if (lower.includes("escalate")) {
    return "escalated";
  }
  if (
    lower.includes("-> ok") ||
    lower.includes("accepted") ||
    lower.includes("verified and written")
  ) {
    return "success";
  }
  return "neutral";
}
