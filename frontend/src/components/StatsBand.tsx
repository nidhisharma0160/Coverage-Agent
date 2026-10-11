import type { ReactNode } from "react";
import { Reveal } from "./Reveal";

// Figures from the README's problem statement, as reported by the
// practice's coordinator — not measured by this prototype.
const ICONS: Record<string, ReactNode> = {
  phone: (
    <path d="M6.5 3.5h3l1.5 4-2 1.5a11 11 0 0 0 6 6l1.5-2 4 1.5v3a2 2 0 0 1-2 2A16 16 0 0 1 4.5 5.5a2 2 0 0 1 2-2Z" />
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  stack: (
    <>
      <rect x="4" y="4" width="16" height="5" rx="1.5" />
      <rect x="4" y="11" width="16" height="5" rx="1.5" />
      <path d="M8 20h8" />
    </>
  ),
  hourglass: <path d="M7 3.5h10M7 20.5h10M8 3.5c0 4 8 5 8 8.5s-8 4.5-8 8.5M16 3.5c0 4-8 5-8 8.5s8 4.5 8 8.5" />,
};

const STATS: { value: string; prefix?: string; label: string; icon: string }[] = [
  { value: "75%", label: "of checks need a phone call", icon: "phone" },
  { prefix: "~", value: "15 min", label: "on hold, per call", icon: "clock" },
  { value: "20+", label: "insurer calls a day", icon: "stack" },
  { prefix: "~", value: "25 hrs", label: "a week spent on hold", icon: "hourglass" },
];

export function StatsBand() {
  return (
    <section className="homePanel statsPanel" aria-labelledby="stats-title">
      <div className="statsGlow" aria-hidden="true" />
      <div className="statsHeader">
        <Reveal>
          <p className="statsKicker">The problem</p>
          <h2 id="stats-title" className="statsTitle">
            One coordinator. <em>Hours</em> on hold, every week.
          </h2>
        </Reveal>
        <Reveal delay={120}>
          <p className="statsLede">
            Insurers&apos; electronic checks often leave out details a surgery
            depends on, so verifying one usually means a phone call, and the
            number that comes back drives the patient&apos;s estimate and
            deposit.
          </p>
        </Reveal>
      </div>
      <dl className="statsGrid">
        {STATS.map((stat, index) => (
          <Reveal key={stat.label} delay={index * 90} className="statItem">
            {/* dt before dd in the DOM (valid <dl>); CSS shows icon,
                number, then label. */}
            <dt className="statLabel">{stat.label}</dt>
            <dd className="statValueWrap">
              <span className="statIcon" aria-hidden="true">
                <svg viewBox="0 0 24 24">{ICONS[stat.icon]}</svg>
              </span>
              <span className="statValue">
                {stat.prefix && <span className="statPrefix">{stat.prefix}</span>}
                {stat.value}
              </span>
            </dd>
          </Reveal>
        ))}
      </dl>
      <p className="statsSource">Figures as reported by the practice&apos;s coordinator.</p>
    </section>
  );
}
