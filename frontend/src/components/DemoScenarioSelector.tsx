"use client";

import type { DemoScenario } from "@/lib/demoScenarios";

export function DemoScenarioSelector({
  scenarios,
  selected,
  onSelect,
}: {
  scenarios: DemoScenario[];
  selected: DemoScenario;
  onSelect: (scenario: DemoScenario) => void;
}) {
  return (
    <div className="scenarioTabs" role="tablist" aria-label="Demo scenario">
      {scenarios.map((scenario) => {
        const isSelected = scenario.apptId === selected.apptId;
        return (
          <button
            key={scenario.apptId}
            type="button"
            role="tab"
            aria-selected={isSelected}
            className={"scenarioTab" + (isSelected ? " scenarioTabActive" : "")}
            onClick={() => onSelect(scenario)}
          >
            <span
              className={
                "badge " +
                (scenario.statusLabel === "VERIFIED" ? "badgeVerified" : "badgeFlagged")
              }
            >
              {scenario.statusLabel}
            </span>
            <span className="scenarioTabTitle">{scenario.title}</span>
            <span className="scenarioTabId">{scenario.apptId}</span>
          </button>
        );
      })}
    </div>
  );
}
