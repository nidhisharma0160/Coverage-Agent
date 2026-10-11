#!/usr/bin/env python3
"""Phase 5B: seed three fixed, readable demo CaseRecords for the dashboard.

Entirely offline — no Bedrock, no live Stedi, no Polly, no AWS of any
kind. Scenario A/B use OfflinePlanner (deterministic, no model); Scenario C
uses a small scripted planner that deliberately submits a benefit reading
that disagrees with what the simulated insurer confirmed, to demonstrate
the validator's mismatch guard — mirroring the same fault-injection
pattern scripts/demo_phone_call.py already uses for its "insurer/model
disagreement" scenario.

Usage (from backend/, with the venv active):
    python scripts/seed_demo_cases.py

Writes to demo_data/cases.json (Settings.demo_data_path's default) via
LocalJSONStore — the same file the dashboard API reads from when
TABLE_NAME is unset. Safe to re-run any number of times: each scenario
uses a fixed appt_id, and LocalJSONStore.put() simply overwrites.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coverage_agent.agent import CaseAgent  # noqa: E402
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
from coverage_agent.store import LocalJSONStore  # noqa: E402

_BACKEND_DIR = Path(__file__).resolve().parents[1]
STEDI_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "stedi")
PHONE_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "phone")
DEMO_DATA_PATH = str(_BACKEND_DIR / "demo_data" / "cases.json")

SCENARIO_A_APPT_ID = "DEMO-A-SUCCESS"
SCENARIO_B_APPT_ID = "DEMO-B-REFUSAL"
SCENARIO_C_APPT_ID = "DEMO-C-CONFLICT"


class _ScriptedPlanner(Planner):
    """Returns PlannedToolCall values from a fixed script, repeating the
    last entry if asked for more turns than scripted — same pattern as
    scripts/demo_phone_call.py's _ScriptedPlanner.
    """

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


def _run(appointment: Appointment, planner: Planner, store: LocalJSONStore) -> None:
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
    store = LocalJSONStore(DEMO_DATA_PATH)

    print("Seeding demo cases (offline only: OfflinePlanner/FixtureClient/")
    print("SimulatedPhoneClient/MockPMClient/LocalJSONStore — no AWS, no live Stedi).")
    print(f"  writing to: {DEMO_DATA_PATH}")
    print()

    # Scenario A: electronic incomplete -> phone "ok", complete+consistent
    # benefits -> VERIFIED with a synthetic-estimate patient portion.
    _run(
        _appointment(SCENARIO_A_APPT_ID, "TENVORA_INSURANCE_INCOMPLETE"),
        OfflinePlanner(),
        store,
    )

    # Scenario B: electronic unsupported -> phone "rep_refused" -> FLAGGED,
    # no estimate, no write-back.
    _run(
        _appointment(SCENARIO_B_APPT_ID, "BREVANTA_INSURANCE_UNSUPPORTED"),
        OfflinePlanner(),
        store,
    )

    # Scenario C: phone confirms annual_max_remaining=$1000, but the
    # (scripted, standing in for a misreading model) submit_coverage claims
    # $1500 — the validator's field-by-field guard must lock the case.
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
    _run(
        _appointment(SCENARIO_C_APPT_ID, "TENVORA_INSURANCE_INCOMPLETE"),
        conflict_planner,
        store,
    )

    print("\nDone. Start the API with:")
    print("    uvicorn coverage_agent.api.main:app --reload --port 8000")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
