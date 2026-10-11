"use client";

import { useEffect, useState } from "react";
import { fetchCases, ApiError } from "@/lib/api";
import type { CaseRecord } from "@/lib/types";
import { CaseListTable } from "@/components/CaseListTable";
import { ScenarioSelector } from "@/components/ScenarioSelector";
import { SummaryCards } from "@/components/SummaryCards";
import { LoadingState, EmptyState, ErrorState } from "@/components/StateBlocks";

export default function DashboardPage() {
  const [cases, setCases] = useState<CaseRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchCases()
      .then((data) => {
        if (!cancelled) setCases(data);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load cases.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="page">
      <header className="pageHero">
        <div className="pageHeroInner">
          <p className="pageKicker">Coordinator view</p>
          <h1 className="pageTitle">
            Case <em>dashboard</em>
          </h1>
          <p className="pageSubtitle">
            Read-only view of dental benefit verification cases.
          </p>
        </div>
      </header>

      <div className="pageBody">
        <p className="demoBanner">
          Demo mode: all cases shown here use synthetic fixtures and
          simulated phone verification. Never a real patient, real payer,
          or real phone call. Two of the three cases were picked on purpose to
          show how the agent handles failures, so they don&apos;t reflect how
          often checks fail. Use a scenario below to jump straight to one.
        </p>

        {!error && cases !== null && <SummaryCards cases={cases} />}

        <ScenarioSelector />

        {error && <ErrorState message={error} />}
        {!error && cases === null && <LoadingState label="Loading cases…" />}
        {!error && cases !== null && cases.length === 0 && (
          <EmptyState label="No cases found. Run scripts/seed_demo_cases.py to generate the three demo scenarios." />
        )}
        {!error && cases !== null && cases.length > 0 && (
          <CaseListTable cases={cases} />
        )}
      </div>
    </main>
  );
}
