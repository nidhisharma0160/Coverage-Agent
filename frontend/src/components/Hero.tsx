import Link from "next/link";
import { TiltCard } from "./TiltCard";
import { MotionToggle } from "./MotionToggle";

// Static product preview — not a live fetch, so marketing pages render
// without depending on API availability. Values mirror the DEMO-A-SUCCESS
// scenario (same procedure, outcome and $80.00 estimate) written as a coordinator
// would see a finished case; the site footer discloses that all case data
// on the site is synthetic.
const PREVIEW_ROWS: { label: string; value: string }[] = [
  { label: "Procedure", value: "Extraction · D7140" },
  { label: "Insurer", value: "Harborview Dental (HD)" },
  { label: "Eligibility check", value: "Active, benefits partial" },
  { label: "Insurer call", value: "5 benefits confirmed" },
  { label: "Validation", value: "All fields matched" },
  { label: "Patient estimate", value: "$80.00" },
];

// Decorative chips that float around the preview card, echoing the steps
// the agent took. aria-hidden: the card itself carries the same facts.
const FLOAT_CHIPS = [
  { text: "Eligibility checked", className: "heroChipA" },
  { text: "Rep confirmed every number", className: "heroChipB" },
  { text: "Fields matched", className: "heroChipC" },
];

export function Hero() {
  return (
    <section className="homeHero">
      <div className="heroOrbs" aria-hidden="true">
        <span className="heroRing heroRingA" />
        <span className="heroRing heroRingB" />
        <span className="heroRing heroRingC" />
      </div>

      <div className="heroCopy">
        <span className="heroKicker heroRise">AI benefits verification</span>
        <h1 className="heroTitle heroRise heroRiseDelay1">
          <span className="heroTitleLine">Less time on hold.</span>{" "}
          <span className="heroTitleLine">
            More time for <em>patients.</em>
          </span>
        </h1>
        <p className="heroLede heroRise heroRiseDelay2">
          Meet your AI insurance verification assistant. Coverage Agent
          checks eligibility, follows up on missing benefits, validates
          coverage information, and keeps your team informed.
        </p>
        <div className="glassBtnGroup heroRise heroRiseDelay3">
          <Link href="/demo" className="glassBtn glassBtnLight">
            Watch Agent Demo
          </Link>
          <Link href="/dashboard" className="glassBtn glassBtnClear">
            Explore Dashboard
          </Link>
        </div>
      </div>

      <div className="heroStage heroRise heroRiseDelay4">
        {FLOAT_CHIPS.map((chip) => (
          <span
            key={chip.text}
            className={`heroChip ${chip.className}`}
            aria-hidden="true"
          >
            <span className="heroChipDot" />
            {chip.text}
          </span>
        ))}

        <TiltCard className="heroCardTilt">
          <div className="heroCard" role="group" aria-label="Verified case preview">
            <div className="heroCardHeader">
              <span className="heroCardLabel">Case CA-2047 · Today, 9:14 AM</span>
              <span className="heroCardStatus">
                <span className="heroCardPulse" aria-hidden="true" />
                Verified
              </span>
            </div>
            <dl className="heroCardRows">
              {PREVIEW_ROWS.map((row) => (
                <div className="heroCardRow" key={row.label}>
                  <dt>{row.label}</dt>
                  <dd>{row.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </TiltCard>
      </div>

      <MotionToggle />
    </section>
  );
}
