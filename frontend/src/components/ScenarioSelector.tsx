import Link from "next/link";

// Fixed appt_ids match backend/scripts/seed_demo_cases.py exactly — these
// are the three required demo scenarios, always easy to find and open.
const SCENARIOS = [
  {
    apptId: "DEMO-A-SUCCESS",
    label: "Scenario A — Successful verification",
    description: "Phone confirms complete benefits; case is verified.",
  },
  {
    apptId: "DEMO-B-REFUSAL",
    label: "Scenario B — Insurer refusal",
    description: "Representative refuses; case is flagged for follow-up.",
  },
  {
    apptId: "DEMO-C-CONFLICT",
    label: "Scenario C — Conflicting information",
    description: "Submitted reading disagrees with the insurer; locked and flagged.",
  },
];

export function ScenarioSelector() {
  return (
    <nav aria-label="Demo scenarios">
      <ul className="scenarioList">
        {SCENARIOS.map((scenario) => (
          <li key={scenario.apptId}>
            <Link
              href={`/cases/${scenario.apptId}`}
              className="scenarioLink"
            >
              <span className="scenarioLabel">{scenario.label}</span>
              <span className="scenarioDescription">
                {scenario.description}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
