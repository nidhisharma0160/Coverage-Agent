"use client";

import { useState } from "react";
import { AgentDemoReplay } from "@/components/AgentDemoReplay";
import { DemoScenarioSelector } from "@/components/DemoScenarioSelector";
import { DEMO_SCENARIOS } from "@/lib/demoScenarios";

export default function AgentDemoPage() {
  const [scenario, setScenario] = useState(DEMO_SCENARIOS[0]);

  return (
    <main className="page">
      <header className="pageHero">
        <div className="pageHeroInner">
          <p className="pageKicker">Recorded replays</p>
          <h1 className="pageTitle">
            Agent <em>demo</em>
          </h1>
          <p className="pageSubtitle">
            Step-by-step replays of three recorded, persisted Coverage Agent
            cases: one successful verification, and two cases that were
            correctly flagged for human review rather than guessed at. Each
            replay narrates a real case record; none of this is a new live
            agent, Stedi, or Bedrock invocation.
          </p>
        </div>
      </header>

      <div className="pageBody">
        <DemoScenarioSelector
          scenarios={DEMO_SCENARIOS}
          selected={scenario}
          onSelect={setScenario}
        />

        <p className="scenarioNote">
          Two of these three cases were picked on purpose to show how the
          agent handles failures. They don&apos;t reflect how often checks fail.
        </p>

        <p className="scenarioDescription">{scenario.shortExplanation}</p>

        {/* key={scenario.apptId} forces a full remount on switch, which is
            what stops any in-flight audio and resets every piece of replay
            state — the same unmount-cleanup effect already relied on for
            route changes, not a separate reset path. */}
        <AgentDemoReplay key={scenario.apptId} scenario={scenario} />
      </div>
    </main>
  );
}
