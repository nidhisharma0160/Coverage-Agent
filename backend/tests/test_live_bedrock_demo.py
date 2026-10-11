"""Offline, zero-cost harness for scripts/live_bedrock_demo.py's narrating
wrappers — proves the wrappers print the expected labels AND never change
the underlying run's outcome (same FakeBedrockClient/moto pattern as
test_e2e_integration_demo.py, reusing its fixtures rather than duplicating
them). This is what must pass before live_bedrock_demo.py is ever run live.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

import e2e_integration_demo as demo  # noqa: E402
import live_bedrock_demo as live_demo  # noqa: E402

from coverage_agent.models import CaseStatus  # noqa: E402
from coverage_agent.payer_client import FixtureClient  # noqa: E402
from coverage_agent.phone.verifier import SimulatedPhoneClient  # noqa: E402
from coverage_agent.pm_client import MockPMClient  # noqa: E402
from coverage_agent.store import DynamoDBStore  # noqa: E402
from tests.test_e2e_integration_demo import (  # noqa: E402
    COMPLETE_BENEFIT,
    REGION,
    _bedrock_planner,
    _tool_use_response,
    dynamo_table,  # noqa: F401 - pytest fixture
)

_STEDI_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "stedi")
_PHONE_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")


def test_narrating_wrappers_preserve_the_exact_same_outcome_as_unwrapped(
    dynamo_table: str,  # noqa: F811 - pytest fixture param, shares name with the import above
    capsys: pytest.CaptureFixture[str],
) -> None:
    real_planner = _bedrock_planner(
        [
            _tool_use_response("check_eligibility", {}),
            _tool_use_response("phone_insurer", {}),
            _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
            _tool_use_response("write_record", {}),
        ]
    )
    real_payer_client = FixtureClient(_STEDI_FIXTURES_DIR)
    real_phone_client = SimulatedPhoneClient(_PHONE_FIXTURES_DIR)
    real_store = DynamoDBStore(table_name=dynamo_table, region=REGION)
    pm_client = MockPMClient()

    planner = live_demo.NarratingPlanner(real_planner)
    payer_client = live_demo.NarratingPayerClient(real_payer_client, "FIXTURE STEDI RESPONSE")
    phone_client = live_demo.NarratingPhoneClient(real_phone_client)
    store = live_demo.NarratingStore(real_store, dynamo_table)

    appointment = demo.make_synthetic_appointment("TEST-NARRATE", demo.SCENARIO_A_PAYER_ID)
    record = demo.run_scenario(appointment, planner, pm_client, store, payer_client, phone_client)

    # Narration must be transparent: identical outcome to the unwrapped path
    # already proven in test_e2e_integration_demo.py.
    assert record.status == CaseStatus.VERIFIED
    assert record.patient_portion is not None
    assert "SYNTHETIC DEMO ESTIMATE" in record.patient_portion.basis
    assert record.escalation is None
    assert len(record.trace) == 4
    assert real_store.get(record.appt_id) is not None

    out = capsys.readouterr().out
    for label in (
        "BEDROCK MODEL DECISION",
        "FIXTURE STEDI RESPONSE",
        "SIMULATED INSURER CALL",
        "DETERMINISTIC VALIDATOR",
        "DYNAMODB PERSISTENCE",
    ):
        assert label in out, f"expected label {label!r} to appear in narrated output"

    # The validator line is derived from the real submit_coverage outcome,
    # not fabricated — must literally say "accepted" since this run's fake
    # responses produce a complete, matching benefit reading.
    assert "accepted" in out


def test_narrating_planner_source_label_passes_through_unchanged() -> None:
    real_planner = _bedrock_planner([_tool_use_response("escalate", {"reason": "test"})])
    wrapped = live_demo.NarratingPlanner(real_planner)
    assert wrapped.source_label == "bedrock"


def test_narrating_store_reports_persistence_without_altering_the_record(
    dynamo_table: str,  # noqa: F811 - pytest fixture param, shares name with the import above
    capsys: pytest.CaptureFixture[str],
) -> None:
    real_store = DynamoDBStore(table_name=dynamo_table, region=REGION)
    store = live_demo.NarratingStore(real_store, dynamo_table)

    real_planner = _bedrock_planner(
        [
            _tool_use_response("check_eligibility", {}),
            _tool_use_response("phone_insurer", {}),
            _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
            _tool_use_response("write_record", {}),
        ]
    )
    appointment = demo.make_synthetic_appointment("TEST-NARRATE-STORE", demo.SCENARIO_A_PAYER_ID)
    record = demo.run_scenario(
        appointment,
        live_demo.NarratingPlanner(real_planner),
        MockPMClient(),
        store,
        FixtureClient(_STEDI_FIXTURES_DIR),
        SimulatedPhoneClient(_PHONE_FIXTURES_DIR),
    )

    persisted = real_store.get(record.appt_id)
    assert persisted is not None
    assert persisted.model_dump(mode="json") == record.model_dump(mode="json")

    out = capsys.readouterr().out
    assert "PutItem" in out
    assert "write confirmed" in out
