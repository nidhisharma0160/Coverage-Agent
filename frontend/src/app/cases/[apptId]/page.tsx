import CaseDetailClient from "./CaseDetailClient";

// Phase 6 static export: `output: "export"` requires every dynamic route
// to know its full set of params at build time. This dashboard exposes
// exactly three approved synthetic scenarios (see
// infra/stacks/coverage_agent_dashboard_stack.py's APPROVED_DEMO_APPT_IDS
// and scripts/seed_demo_public_table.py) — that fixed, known set is
// exactly what makes static export viable here, so this list must stay
// in sync with those two.
export function generateStaticParams() {
  return [
    { apptId: "DEMO-A-SUCCESS" },
    { apptId: "DEMO-B-REFUSAL" },
    { apptId: "DEMO-C-CONFLICT" },
  ];
}

export default function CaseDetailPage() {
  return <CaseDetailClient />;
}
