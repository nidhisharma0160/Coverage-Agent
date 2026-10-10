import Link from "next/link";
import { Hero } from "@/components/Hero";
import { FeatureGrid } from "@/components/FeatureGrid";
import { HowItWorks } from "@/components/HowItWorks";

export default function MarketingHomePage() {
  return (
    <main>
      <Hero />
      <FeatureGrid />
      <HowItWorks />
      <section className="section">
        <div className="ctaBand">
          <h2 className="sectionHeadline">See it run</h2>
          <p className="sectionSubtext">
            Watch a replay of a real, verified Coverage Agent execution, or
            browse the read-only case dashboard.
          </p>
          <div
            className="btnGroup"
            style={{ justifyContent: "center", marginTop: "1.5rem" }}
          >
            <Link href="/demo" className="btn btnPrimary">
              Watch Agent Demo
            </Link>
            <Link href="/dashboard" className="btn btnSecondary">
              Explore Dashboard
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}
