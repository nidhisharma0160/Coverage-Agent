import type { ToolCallRecord } from "@/lib/types";

export function OutcomeSummaryCard({
  title,
  simulatedLabel,
  entry,
  notAttemptedLabel,
}: {
  title: string;
  simulatedLabel?: string;
  entry: ToolCallRecord | undefined;
  notAttemptedLabel: string;
}) {
  return (
    <div className="card">
      <h2 className="cardTitle">
        {title}
        {simulatedLabel && (
          <span
            className="badge badgeSynthetic"
            style={{ marginLeft: "0.6rem", verticalAlign: "middle" }}
          >
            {simulatedLabel}
          </span>
        )}
      </h2>
      {entry ? (
        <p className="fieldValue">{entry.outcome_summary}</p>
      ) : (
        <p className="fieldValueUnknown">{notAttemptedLabel}</p>
      )}
    </div>
  );
}
