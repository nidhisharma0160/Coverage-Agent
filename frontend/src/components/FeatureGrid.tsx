import type { ReactNode } from "react";
import { Reveal } from "./Reveal";

// 24px line icons, drawn with currentColor so they follow the theme.
const ICONS: Record<string, ReactNode> = {
  bolt: <path d="M13 3 5 14h6l-1 7 8-11h-6l1-7Z" />,
  phone: (
    <path d="M6.5 3.5h3l1.5 4-2 1.5a11 11 0 0 0 6 6l1.5-2 4 1.5v3a2 2 0 0 1-2 2A16 16 0 0 1 4.5 5.5a2 2 0 0 1 2-2Z" />
  ),
  shield: (
    <>
      <path d="M12 3 5 6v5c0 4.5 3 8.2 7 10 4-1.8 7-5.5 7-10V6l-7-3Z" />
      <path d="m8.8 12 2.2 2.2 4.2-4.4" />
    </>
  ),
  calc: (
    <>
      <rect x="5" y="3" width="14" height="18" rx="2.5" />
      <path d="M8.5 7.5h7M8.5 12h1M11.5 12h1M14.5 12h1M8.5 16h1M11.5 16h1M14.5 16h1" />
    </>
  ),
  handoff: (
    <>
      <circle cx="9" cy="8" r="3.2" />
      <path d="M3.5 20a5.5 5.5 0 0 1 11 0M15.5 9.5h5M18 7l2.5 2.5L18 12" />
    </>
  ),
  trail: (
    <path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01" />
  ),
};

const FEATURES: { icon: string; title: string; text: string }[] = [
  {
    icon: "bolt",
    title: "Automated eligibility checks",
    text: "Electronic eligibility is checked first, in seconds, through a real third-party eligibility API. No phone call unless it's actually needed.",
  },
  {
    icon: "phone",
    title: "Intelligent follow-up for missing information",
    text: "When electronic data is incomplete, the agent follows up through a simulated insurer phone call to fill in exactly what's missing.",
  },
  {
    icon: "shield",
    title: "Deterministic benefit validation",
    text: "Every value the agent reports is checked field-by-field against the authoritative source in plain, auditable code, never just trusted.",
  },
  {
    icon: "calc",
    title: "Transparent financial estimates",
    text: "Patient-portion math runs in deterministic code, not the model, and every estimate is clearly labeled with its basis, never a silent guess.",
  },
  {
    icon: "handoff",
    title: "Human escalation when verification fails",
    text: "Unknown, incomplete, or conflicting information is never guessed. It's handed to a coordinator with a plain-language reason and checklist.",
  },
  {
    icon: "trail",
    title: "Complete audit trails",
    text: "Every case keeps a full tool-call timeline and (when applicable) a call transcript, so any outcome can be reviewed end to end.",
  },
];

export function FeatureGrid() {
  return (
    <section id="product" className="homePanel productPanel">
      <div className="productOrbs" aria-hidden="true" />
      <Reveal className="homeHeader">
        <p className="homeKicker">Product</p>
        <h2 className="homeTitle">
          Built for the <em>coordinator</em> behind every surgery
        </h2>
        <p className="homeLede">
          Coverage Agent handles the verification workflow end to end, with
          safety rules enforced in code, not left to a model&apos;s judgment.
        </p>
      </Reveal>
      <div className="bentoGrid">
        {FEATURES.map((feature, index) => (
          <Reveal key={feature.title} delay={(index % 3) * 90} className="bentoCell">
            <article className="bentoCard">
              <span className="bentoIcon" aria-hidden="true">
                <svg viewBox="0 0 24 24">{ICONS[feature.icon]}</svg>
              </span>
              <h3 className="bentoTitle">{feature.title}</h3>
              <p className="bentoText">{feature.text}</p>
            </article>
          </Reveal>
        ))}
      </div>
    </section>
  );
}
