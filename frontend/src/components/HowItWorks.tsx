const STEPS: { title: string; text: string; simulated?: boolean }[] = [
  {
    title: "Clinic appointment",
    text: "An upcoming appointment needs its insurance benefits verified before the visit.",
  },
  {
    title: "Bedrock agent",
    text: "An Amazon Bedrock model (Claude Haiku 4.5) chooses the next action — it never does the math and never sees patient identifiers.",
  },
  {
    title: "Stedi eligibility API",
    text: "Electronic eligibility is checked first, in test mode against a real third-party API, the cheapest and fastest path.",
  },
  {
    title: "Simulated insurer follow-up",
    text: "When electronic data is incomplete, a simulated phone call fills in what's missing — not a real call to a real insurer.",
    simulated: true,
  },
  {
    title: "Benefit validation",
    text: "The model's reading is checked field-by-field against the authoritative source in deterministic code, never just trusted.",
  },
  {
    title: "Case result and audit trail",
    text: "A verified estimate is recorded, or the case is flagged for a human — either way, with a full, reviewable trail.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="section sectionSurface">
      <div className="sectionHeader">
        <p className="sectionEyebrow">How it works</p>
        <h2 className="sectionHeadline">One workflow, six steps</h2>
        <p className="sectionSubtext">
          This is a working prototype: electronic checks run against a real
          test-mode API, and the insurer phone step is simulated rather than
          a live call. No production clinic integration exists yet.
        </p>
      </div>
      <div className="workflow">
        {STEPS.map((step, index) => (
          <div key={step.title} style={{ display: "flex", alignItems: "center" }}>
            <div className="workflowStep">
              <span className="workflowStepIndex">{index + 1}</span>
              <div className="workflowStepTitle">
                {step.title}
                {step.simulated && (
                  <span className="simulatedTag" style={{ display: "block", marginTop: "0.35rem" }}>
                    Simulated
                  </span>
                )}
              </div>
              <p className="workflowStepText">{step.text}</p>
            </div>
            {index < STEPS.length - 1 && (
              <span className="workflowArrow" aria-hidden="true">
                →
              </span>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
