import type { CaseRecord } from "@/lib/types";

export function SummaryCards({ cases }: { cases: CaseRecord[] }) {
  const verified = cases.filter((c) => c.status === "verified").length;
  const flagged = cases.filter((c) => c.status === "flagged").length;

  return (
    <div className="summaryCardRow" role="group" aria-label="Case summary">
      <div className="summaryCard summaryCardTotal">
        <div className="summaryCardLabel">Total cases</div>
        <div className="summaryCardValue">{cases.length}</div>
      </div>
      <div className="summaryCard summaryCardVerified">
        <div className="summaryCardLabel">Verified</div>
        <div className="summaryCardValue">{verified}</div>
      </div>
      <div className="summaryCard summaryCardFlagged">
        <div className="summaryCardLabel">Flagged</div>
        <div className="summaryCardValue">{flagged}</div>
      </div>
    </div>
  );
}
