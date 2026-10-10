const FEATURES: { icon: string; title: string; text: string }[] = [
  {
    icon: "⚡",
    title: "Automated eligibility checks",
    text: "Electronic eligibility is checked first, in seconds, through a real third-party eligibility API — no phone call unless it's actually needed.",
  },
  {
    icon: "🔁",
    title: "Intelligent follow-up for missing information",
    text: "When electronic data is incomplete, the agent follows up through a simulated insurer phone call to fill in exactly what's missing.",
  },
  {
    icon: "✅",
    title: "Deterministic benefit validation",
    text: "Every value the agent reports is checked field-by-field against the authoritative source in plain, auditable code — never just trusted.",
  },
  {
    icon: "💲",
    title: "Transparent financial estimates",
    text: "Patient-portion math runs in deterministic code, not the model, and every estimate is clearly labeled with its basis — never a silent guess.",
  },
  {
    icon: "🧑‍⚕️",
    title: "Human escalation when verification fails",
    text: "Unknown, incomplete, or conflicting information is never guessed — it's handed to a coordinator with a plain-language reason and checklist.",
  },
  {
    icon: "📜",
    title: "Complete audit trails",
    text: "Every case keeps a full tool-call timeline and (when applicable) a call transcript, so any outcome can be reviewed end to end.",
  },
];

export function FeatureGrid() {
  return (
    <section id="product" className="section">
      <div className="sectionHeader">
        <p className="sectionEyebrow">Product</p>
        <h2 className="sectionHeadline">Built for the coordinator, not a demo</h2>
        <p className="sectionSubtext">
          Coverage Agent handles the verification workflow end to end, with
          safety rules enforced in code — not left to a model&apos;s judgment.
        </p>
      </div>
      <div className="featureGrid">
        {FEATURES.map((feature) => (
          <article className="featureCard" key={feature.title}>
            <div className="featureIcon" aria-hidden="true">
              {feature.icon}
            </div>
            <h3 className="featureTitle">{feature.title}</h3>
            <p className="featureText">{feature.text}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
