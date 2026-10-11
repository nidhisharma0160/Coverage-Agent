#!/usr/bin/env python3
"""Phase 6 public demo deployment: seeds exactly the three approved
synthetic scenarios into the dedicated public demo DynamoDB table
(`coverage-agent-demo-public`, created by infra/'s CDK stack) — never the
real `coverage-agent-cases` table the live agent writes to.

Entirely offline — no Bedrock, no live Stedi, no Polly. Reuses the exact
same scenario construction as scripts/seed_demo_cases.py (OfflinePlanner
for A/B, a scripted mismatch planner for C), just targeting DynamoDBStore
instead of LocalJSONStore. Safe to re-run: each scenario uses a fixed
appt_id matching infra's APPROVED_DEMO_APPT_IDS, and DynamoDBStore.put()
only raises if an existing record's content would change — rerunning with
the same fixtures is a no-op.

DO NOT RUN without explicit approval — this writes to a real DynamoDB
table (though only ever the three approved synthetic records, never a
live Bedrock/Stedi/Polly call).

Usage (from backend/, with the venv active):
    AWS_PROFILE=coverage-agent-dev \\
        python scripts/seed_demo_public_table.py
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coverage_agent.agent import CaseAgent  # noqa: E402
from coverage_agent.config import Settings  # noqa: E402
from coverage_agent.models import Appointment, DataSourceType, ToolName  # noqa: E402
from coverage_agent.payer_client import FixtureClient  # noqa: E402
from coverage_agent.phone.verifier import SimulatedPhoneClient  # noqa: E402
from coverage_agent.planner import (  # noqa: E402
    CaseContext,
    OfflinePlanner,
    PlannedToolCall,
    Planner,
)
from coverage_agent.pm_client import MockPMClient  # noqa: E402
from coverage_agent.store import DynamoDBStore  # noqa: E402

_BACKEND_DIR = Path(__file__).resolve().parents[1]
STEDI_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "stedi")
PHONE_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "phone")

PUBLIC_DEMO_TABLE_NAME = "coverage-agent-demo-public"

# Must match infra/stacks/coverage_agent_dashboard_stack.py's
# APPROVED_DEMO_APPT_IDS exactly — these are the only three records the
# public API will ever serve, by both this table's contents and the
# Lambda's own allowlist (defense in depth).
SCENARIO_A_APPT_ID = "DEMO-A-SUCCESS"
SCENARIO_B_APPT_ID = "DEMO-B-REFUSAL"
SCENARIO_C_APPT_ID = "DEMO-C-CONFLICT"


class _ScriptedPlanner(Planner):
    def __init__(self, script: list[PlannedToolCall]):
        self._script = script
        self._index = 0

    def next_action(self, context: CaseContext) -> PlannedToolCall:
        call = self._script[min(self._index, len(self._script) - 1)]
        self._index += 1
        return call


def _appointment(appt_id: str, payer_id: str) -> Appointment:
    return Appointment(
        appt_id=appt_id,
        payer_id=payer_id,
        procedure_codes=["D7140"],
        visit_date=date(2026, 10, 12),
        procedure_fee=200.0,
        patient_name="Synthetic Patient",
        patient_dob=date(1990, 1, 1),
        member_id="SYN-DEMO-0001",
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )


def _run(appointment: Appointment, planner: Planner, store: DynamoDBStore) -> None:
    agent = CaseAgent(
        planner=planner,
        payer_client=FixtureClient(STEDI_FIXTURES_DIR),
        phone_client=SimulatedPhoneClient(PHONE_FIXTURES_DIR),
        pm_client=MockPMClient(),
        store=store,
    )
    record = agent.run_case(appointment)
    print(f"  {appointment.appt_id}: {record.status.value}")


def main() -> int:
    settings = Settings()
    store = DynamoDBStore(
        table_name=PUBLIC_DEMO_TABLE_NAME,
        region=settings.aws_region,
        profile_name=settings.aws_profile,
    )

    print("Seeding the PUBLIC demo table (offline only: OfflinePlanner/FixtureClient/")
    print("SimulatedPhoneClient/MockPMClient — no AWS Bedrock/Stedi/Polly calls).")
    print(f"  table : {PUBLIC_DEMO_TABLE_NAME}")
    print(f"  region: {settings.aws_region}")
    print()

    _run(_appointment(SCENARIO_A_APPT_ID, "TENVORA_INSURANCE_INCOMPLETE"), OfflinePlanner(), store)
    _run(_appointment(SCENARIO_B_APPT_ID, "BREVANTA_INSURANCE_UNSUPPORTED"), OfflinePlanner(), store)

    wrong_reading = {
        "active": True,
        "covered": True,
        "coinsurance_percent": 0.8,
        "deductible_remaining": 50.0,
        "annual_max_remaining": 1500.0,  # phone actually confirms 1000.0
    }
    conflict_planner = _ScriptedPlanner(
        [
            PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
            PlannedToolCall(ToolName.PHONE_INSURER, {}),
            PlannedToolCall(ToolName.SUBMIT_COVERAGE, wrong_reading),
            PlannedToolCall(ToolName.ESCALATE, {}),
        ]
    )
    _run(_appointment(SCENARIO_C_APPT_ID, "TENVORA_INSURANCE_INCOMPLETE"), conflict_planner, store)

    print("\nDone. Public demo table now contains exactly these three records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
