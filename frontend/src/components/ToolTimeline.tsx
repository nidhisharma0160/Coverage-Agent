import type { ToolCallRecord } from "@/lib/types";
import { formatTimestamp, formatToolName } from "@/lib/format";
import { friendlyActionLabel } from "@/lib/actionLabels";
import { classifyOutcome } from "@/lib/trace";

const INDICATOR_LABEL: Record<string, string> = {
  success: "Success",
  rejected: "Rejected",
  escalated: "Escalated",
  neutral: "Recorded",
};

const INDICATOR_CLASS: Record<string, string> = {
  success: "badge badgeVerified",
  rejected: "badge badgeFlagged",
  escalated: "badge badgeSynthetic",
  neutral: "badge badgeInProgress",
};

const PLANNER_SOURCE_LABEL: Record<string, string> = {
  bedrock: "Live Amazon Bedrock decision",
  offline_scripted: "Scripted / offline planner",
};

export function PlannerProvenanceNote({
  plannerSource,
}: {
  plannerSource: string | null;
}) {
  const label = plannerSource
    ? PLANNER_SOURCE_LABEL[plannerSource] ?? plannerSource
    : "Unknown planner";
  return (
    <p className="plannerProvenance">
      Decisions for this case were made by: <strong>{label}</strong>
    </p>
  );
}

export function ToolTimeline({
  trace,
  plannerSource,
}: {
  trace: ToolCallRecord[];
  plannerSource: string | null;
}) {
  if (trace.length === 0) {
    return (
      <p className="fieldValueUnknown">
        No tool calls were recorded for this case.
      </p>
    );
  }

  return (
    <>
      <PlannerProvenanceNote plannerSource={plannerSource} />
      <ol className="timeline">
        {trace.map((entry, index) => {
          const kind = classifyOutcome(entry.outcome_summary);
          return (
            <li className="timelineItem" key={`${entry.turn}-${entry.tool}`}>
              <div className="timelineTurn">
                Step {index + 1} · {formatTimestamp(entry.timestamp)}
              </div>
              <div className="timelineAction">
                <span className="timelineActionLabel">
                  {friendlyActionLabel(entry.tool)}
                </span>
                <span className={INDICATOR_CLASS[kind]}>
                  {INDICATOR_LABEL[kind]}
                </span>
              </div>
              <details className="timelineDetails">
                <summary>Technical details</summary>
                <div className="fieldGrid">
                  <div>
                    <div className="fieldLabel">Tool name</div>
                    <div className="fieldValue">
                      {entry.tool} ({formatToolName(entry.tool)})
                    </div>
                  </div>
                  <div>
                    <div className="fieldLabel">Raw outcome</div>
                    <div className="fieldValue">{entry.outcome_summary}</div>
                  </div>
                </div>
              </details>
            </li>
          );
        })}
      </ol>
    </>
  );
}
