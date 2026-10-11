import Link from "next/link";
import { Hero } from "@/components/Hero";
import { StatsBand } from "@/components/StatsBand";
import { FeatureGrid } from "@/components/FeatureGrid";
import { HowItWorks } from "@/components/HowItWorks";
import { Reveal } from "@/components/Reveal";
import { CallSnapshot, CheckSnapshot } from "@/components/HomeSnapshots";
import "./home.css";

export default function MarketingHomePage() {
  return (
    <main className="home">
      <Hero />
      <StatsBand />
      <section className="homePanel snapshotPanel callPanel" aria-labelledby="call-title">
        <Reveal className="homeHeader">
          <p className="homeKicker">Step 2 · Called the insurer</p>
          <h2 id="call-title" className="homeTitle">
            Watch it <em>make the call</em>
          </h2>
          <p className="homeLede">
            When electronic eligibility comes back incomplete, Coverage Agent
            phones the insurer, asks for each benefit and reads every number
            back before accepting it.
          </p>
        </Reveal>
        <div className="snapshotBody">
          <CallSnapshot />
        </div>
      </section>
      <FeatureGrid />
      <section className="homePanel snapshotPanel checkPanel invertPanel" aria-labelledby="check-title">
        <Reveal className="homeHeader">
          <p className="homeKicker">Step 3 · Submitted benefit reading</p>
          <h2 id="check-title" className="homeTitle">
            Nothing is written until <em>every field matches</em>
          </h2>
          <p className="homeLede">
            The agent reports what it heard. Plain code, not the model,
            compares each value with what the insurer confirmed, and a single
            mismatch locks the case.
          </p>
        </Reveal>
        <div className="snapshotBody">
          <CheckSnapshot />
        </div>
      </section>
      <HowItWorks />
      <section className="homePanel ctaPanel">
        <div className="ctaOrb" aria-hidden="true" />
        <Reveal className="ctaInner">
          <h2 className="homeTitle homeTitleLight ctaTitle">
            See it <em>run</em>
          </h2>
          {/* Non-breaking hyphen keeps "read-only" on one line. */}
          <p className="homeLede homeLedeLight">
            Watch a replay of a real, verified Coverage Agent execution, or
            browse the read&#8209;only case dashboard.
          </p>
          <div className="glassBtnGroup">
            <Link href="/demo" className="glassBtn glassBtnLight">
              Watch Agent Demo
            </Link>
            <Link href="/dashboard" className="glassBtn glassBtnClear">
              Explore Dashboard
            </Link>
          </div>
        </Reveal>
      </section>
    </main>
  );
}
