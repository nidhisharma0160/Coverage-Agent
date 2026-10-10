import Link from "next/link";

// Static, illustrative preview — not a live fetch. Marketing pages should
// render without depending on API availability. Values mirror the real
// DEMO-A-SUCCESS scenario (see lib/testFixtures.ts / the live dashboard)
// but are presented here purely as a product preview, clearly labeled
// synthetic, never as a real patient quote.
const PREVIEW_ROWS: { label: string; value: string }[] = [
  { label: "Status", value: "Verified" },
  { label: "Eligibility check", value: "Electronic — incomplete" },
  { label: "Insurer follow-up", value: "Simulated call — complete" },
  { label: "Validation", value: "Matched payer data" },
  { label: "Patient estimate", value: "$80.00 (synthetic demo)" },
];

export function Hero() {
  return (
    <section className="hero">
      <div className="heroInner">
        <div>
          <span className="heroEyebrow">AI benefits verification</span>
          <h1 className="heroHeadline">
            Less time on hold. More time for patients.
          </h1>
          <p className="heroSubtext">
            Meet your AI insurance verification assistant. Coverage Agent
            checks eligibility, follows up on missing benefits, validates
            coverage information, and keeps your team informed.
          </p>
          <div className="btnGroup">
            <Link href="/demo" className="btn btnPrimary">
              Watch Agent Demo
            </Link>
            <Link href="/dashboard" className="btn btnSecondary">
              Explore Dashboard
            </Link>
          </div>
        </div>

        <div className="heroPreview" aria-label="Illustrative verified case preview">
          <div className="heroPreviewLabel">Illustrative case preview</div>
          <dl>
            {PREVIEW_ROWS.map((row) => (
              <div className="heroPreviewRow" key={row.label}>
                <dt>{row.label}</dt>
                <dd>{row.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}
