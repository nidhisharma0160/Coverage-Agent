// Config for the three publicly-allowlisted demo cases (see
// infra/stacks/coverage_agent_dashboard_stack.py's APPROVED_DEMO_APPT_IDS).
// Each entry only carries display copy and where to find that scenario's
// own audio manifest — every fact about what actually happened (tool
// sequence, transcript, escalation, estimate) comes from the persisted
// CaseRecord fetched at render time, never from this file.
export interface DemoScenario {
  apptId: string;
  title: string;
  statusLabel: "VERIFIED" | "FLAGGED";
  shortExplanation: string;
  audioManifestUrl: string;
}

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    apptId: "DEMO-A-SUCCESS",
    title: "Successful verification",
    statusLabel: "VERIFIED",
    shortExplanation:
      "Electronic eligibility was incomplete, so the agent called the insurer, every benefit was confirmed on a read-back, and a $80.00 patient estimate was computed in code and written.",
    audioManifestUrl: "/audio/demo-a-success/manifest.json",
  },
  {
    apptId: "DEMO-B-REFUSAL",
    title: "Insurer refusal",
    statusLabel: "FLAGGED",
    shortExplanation:
      "This payer doesn't support electronic eligibility, and the representative refused to continue with an automated caller. The case is escalated for a manual call, and no estimate is written.",
    audioManifestUrl: "/audio/demo-b-refusal/manifest.json",
  },
  {
    apptId: "DEMO-C-CONFLICT",
    title: "Conflicting benefits",
    statusLabel: "FLAGGED",
    shortExplanation:
      "The insurer confirmed a $1,000.00 remaining annual maximum on the call, but the submitted reading said $1,500.00. The mismatch is caught by code before anything is written, and the case is escalated.",
    audioManifestUrl: "/audio/demo-c-conflict/manifest.json",
  },
];
