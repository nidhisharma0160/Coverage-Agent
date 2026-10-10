"use client";

import { useState } from "react";
import { AgentDemoReplay } from "@/components/AgentDemoReplay";
import { DemoScenarioSelector } from "@/components/DemoScenarioSelector";
import { DEMO_SCENARIOS } from "@/lib/demoScenarios";

export default function AgentDemoPage() {
  const [scenario, setScenario] = useState(DEMO_SCENARIOS[0]);

  return (
    <main className="page">
      <header className="pageHeader">
        <h1 className="pageTitle">Agent demo</h1>
        <p className="pageSubtitle">
          Step-by-step replays of three recorded, persisted Coverage Agent
          cases — one successful verification, and two cases that were
          correctly flagged for human review rather than guessed at. Each
          replay narrates a real case record; none of this is a new live
          agent, Stedi, or Bedrock invocation.
        </p>
      </header>

      <DemoScenarioSelector
        scenarios={DEMO_SCENARIOS}
        selected={scenario}
        onSelect={setScenario}
      />

      <p className="scenarioDescription">{scenario.shortExplanation}</p>

      {/* key={scenario.apptId} forces a full remount on switch, which is
          what stops any in-flight audio and resets every piece of replay
          state — the same unmount-cleanup effect already relied on for
          route changes, not a separate reset path. */}
      <AgentDemoReplay key={scenario.apptId} scenario={scenario} />
    </main>
  );
}
