import type { CaseRecord } from "@/lib/types";

// Requirement: a concise outcome summary at the very top of each case,
// built ONLY from fields already on the persisted record — never
// inferring e.g. write-back from status alone.
export function OutcomeSummaryBanner({ record }: { record: CaseRecord }) {
  if (record.status === "verified") {
    const hasEstimate = record.patient_portion !== null;
    return (
      <div className="card outcomeSummary outcomeSummaryVerified">
        <p className="outcomeSummaryText">
          <strong>Benefits validated.</strong>{" "}
          {hasEstimate
            ? "A synthetic patient estimate is available below."
            : "No patient estimate was computed for this case."}{" "}
          {record.pm_write_back_completed
            ? "The mock practice-management write-back completed."
            : "No practice-management write-back has been recorded for this case."}
        </p>
      </div>
    );
  }

  if (record.status === "flagged") {
    return (
      <div className="card outcomeSummary outcomeSummaryFlagged">
        <p className="outcomeSummaryText">
          <strong>Verification blocked.</strong>{" "}
          {record.escalation
            ? record.escalation.message
            : "This case was escalated for human review."}{" "}
          No patient estimate or financial write-back occurred.
        </p>
      </div>
    );
  }

  return (
    <div className="card outcomeSummary">
      <p className="outcomeSummaryText">This case is still in progress.</p>
    </div>
  );
}
