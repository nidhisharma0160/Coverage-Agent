import type { CaseStatus } from "@/lib/types";

const LABELS: Record<CaseStatus, string> = {
  verified: "Verified",
  flagged: "Flagged",
  in_progress: "In progress",
};

const CLASS_NAMES: Record<CaseStatus, string> = {
  verified: "badge badgeVerified",
  flagged: "badge badgeFlagged",
  in_progress: "badge badgeInProgress",
};

export function StatusBadge({ status }: { status: CaseStatus }) {
  return <span className={CLASS_NAMES[status]}>{LABELS[status]}</span>;
}
