import { formatToolName } from "./format";

const FRIENDLY_ACTION_LABELS: Record<string, string> = {
  check_eligibility: "Checked electronic eligibility",
  phone_insurer: "Called the insurer",
  submit_coverage: "Submitted benefit reading",
  write_record: "Wrote verified record",
  escalate: "Escalated to human review",
};

export function friendlyActionLabel(tool: string): string {
  return FRIENDLY_ACTION_LABELS[tool] ?? formatToolName(tool);
}
