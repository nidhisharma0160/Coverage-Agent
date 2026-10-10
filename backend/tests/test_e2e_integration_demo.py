"""Offline end-to-end harness for Phase 5A — drives all three scenarios
through the REAL scripts/e2e_integration_demo.py functions (not a
reimplementation), using a FakeBedrockClient standing in for live Bedrock
and a moto-backed DynamoDBStore standing in for the real table. This is
the harness that must pass before scripts/e2e_integration_demo.py is ever
run live. No test here touches a real socket (conftest.block_network would
fail the suite if one did).
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import boto3
import pytest
from moto import mock_aws

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

import e2e_integration_demo as demo  # noqa: E402

from coverage_agent.models import CaseStatus  # noqa: E402
from coverage_agent.planner import BedrockPlanner  # noqa: E402
from coverage_agent.pm_client import MockPMClient  # noqa: E402
from coverage_agent.store import DynamoDBStore  # noqa: E402

TABLE_NAME = "test-e2e-coverage-agent-cases"
REGION = "us-west-2"


@pytest.fixture
def dynamo_table() -> Iterator[str]:
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)
        client.create_table(
            TableName=TABLE_NAME,
            KeySchema=[{"AttributeName": "appt_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "appt_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield TABLE_NAME


def _tool_use_response(
    name: str, input_: dict[str, Any] | None, usage: dict[str, int] | None = None
) -> dict[str, Any]:
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"toolUse": {"toolUseId": "t1", "name": name, "input": input_}}],
            }
        },
        "stopReason": "tool_use",
        "usage": usage or {"inputTokens": 100, "outputTokens": 10},
    }


class FakeBedrockClient:
    def __init__(self, responses: list[dict[str, Any]]):
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return self._responses.pop(0)


def _bedrock_planner(responses: list[dict[str, Any]]) -> BedrockPlanner:
    client = FakeBedrockClient(responses)
    return BedrockPlanner(
        model_id="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        region=REGION,
        client=client,
        max_retries=0,
        max_total_calls=8,
    )


COMPLETE_BENEFIT = {
    "active": True,
    "covered": True,
    "coinsurance_percent": 0.8,
    "deductible_remaining": 50.0,
    "annual_max_remaining": 1000.0,
}


class TestScenarioASuccessfulVerification:
    def test_well_behaved_model_produces_verified_record(self, dynamo_table: str) -> None:
        planner = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
                _tool_use_response("write_record", {}),
            ]
        )
        pm_client = MockPMClient()
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-A", demo.SCENARIO_A_PAYER_ID)

        record = demo.run_scenario(appointment, planner, pm_client, store)

        assert record.status == CaseStatus.VERIFIED
        assert record.patient_portion is not None
        assert record.patient_portion.is_synthetic_estimate is True
        assert "SYNTHETIC DEMO ESTIMATE" in record.patient_portion.basis
        assert record.escalation is None

        report = demo.build_report("Scenario A", record, pm_client, store, planner)
        assert report.pm_write_back_occurred is True
        assert report.dynamodb_persisted is True
        assert report.dynamodb_matches_record is True
        assert report.bedrock_call_count == 4
        assert report.bedrock_input_tokens == 400  # 4 calls * 100
        assert report.bedrock_output_tokens == 40  # 4 calls * 10
        assert report.final_status == "verified"
        # Exact tool sequence is reportable and matches what actually ran.
        assert len(report.tool_sequence) == 4

    def test_unique_appointment_ids_never_collide_across_runs(self, dynamo_table: str) -> None:
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        a1 = demo.make_synthetic_appointment("TEST-A", demo.SCENARIO_A_PAYER_ID)
        a2 = demo.make_synthetic_appointment("TEST-A", demo.SCENARIO_A_PAYER_ID)
        assert a1.appt_id != a2.appt_id

        planner1 = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
                _tool_use_response("write_record", {}),
            ]
        )
        planner2 = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
                _tool_use_response("write_record", {}),
            ]
        )
        demo.run_scenario(a1, planner1, MockPMClient(), store)
        demo.run_scenario(a2, planner2, MockPMClient(), store)  # no CaseVersionConflictError

        assert store.get(a1.appt_id) is not None
        assert store.get(a2.appt_id) is not None


class TestScenarioBInsurerRefusal:
    def test_refusal_produces_flagged_record_with_no_write_back(
        self, dynamo_table: str
    ) -> None:
        planner = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("escalate", {"code": "rep_refused"}),
            ]
        )
        pm_client = MockPMClient()
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-B", demo.SCENARIO_B_PAYER_ID)

        record = demo.run_scenario(appointment, planner, pm_client, store)

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "rep_refused"
        assert record.escalation.checklist  # a useful, non-empty follow-up checklist
        assert record.patient_portion is None

        report = demo.build_report("Scenario B", record, pm_client, store, planner)
        assert report.pm_write_back_occurred is False
        assert report.dynamodb_persisted is True
        assert report.dynamodb_matches_record is True
        assert report.final_status == "flagged"


class TestScenarioCConflictingInformation:
    """Offline only, per Phase 5A's explicit boundary — never attempted
    live. Simulates a model that misreads the phone-confirmed
    annual_max_remaining ($1000) as $1500 when submitting coverage.
    """

    def test_mismatch_locks_case_and_identifies_disputed_field(
        self, dynamo_table: str
    ) -> None:
        wrong_benefit = dict(COMPLETE_BENEFIT)
        wrong_benefit["annual_max_remaining"] = 1500.0

        planner = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", wrong_benefit),
                _tool_use_response("escalate", {}),
            ]
        )
        pm_client = MockPMClient()
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-C", demo.SCENARIO_A_PAYER_ID)

        record = demo.run_scenario(appointment, planner, pm_client, store)

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "field_mismatch"
        assert record.escalation.disputed_fields == ["annual_max_remaining"]
        assert record.patient_portion is None

        report = demo.build_report("Scenario C", record, pm_client, store, planner)
        assert report.pm_write_back_occurred is False
        assert report.dynamodb_persisted is True
        assert report.dynamodb_matches_record is True
        assert report.disputed_fields == ["annual_max_remaining"]


class TestSafetyProperties:
    def test_no_phi_or_secrets_in_dynamodb_item(self, dynamo_table: str) -> None:
        planner = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
                _tool_use_response("write_record", {}),
            ]
        )
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-SAFE", demo.SCENARIO_A_PAYER_ID)

        record = demo.run_scenario(appointment, planner, MockPMClient(), store)

        raw_client = boto3.client("dynamodb", region_name=REGION)
        raw_item = raw_client.get_item(
            TableName=dynamo_table, Key={"appt_id": {"S": record.appt_id}}
        )["Item"]
        blob = str(raw_item)
        for forbidden in ("Synthetic Patient", "SYN-DEMO-0001", "1990-01-01"):
            assert forbidden not in blob

    def test_no_phi_sent_to_bedrock_in_any_turn(self, dynamo_table: str) -> None:
        planner = _bedrock_planner(
            [
                _tool_use_response("check_eligibility", {}),
                _tool_use_response("phone_insurer", {}),
                _tool_use_response("submit_coverage", COMPLETE_BENEFIT),
                _tool_use_response("write_record", {}),
            ]
        )
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-PHI", demo.SCENARIO_A_PAYER_ID)

        demo.run_scenario(appointment, planner, MockPMClient(), store)

        fake_client = planner._get_client()  # noqa: SLF001 - inspecting what was actually sent
        assert isinstance(fake_client, FakeBedrockClient)
        for call in fake_client.calls:
            full_text = str(call)
            for forbidden in ("Synthetic Patient", "SYN-DEMO-0001", "1990-01-01"):
                assert forbidden not in full_text

    def test_budget_exhaustion_escalates_rather_than_crashing(self, dynamo_table: str) -> None:
        """A model stuck repeating the same guard-rejected call would
        normally hit MAX_TURNS=8 inside agent.py. The separate, stricter
        BedrockPlanner-level budget (set lower here) must also fail safe
        — raising BedrockBudgetExceededError, which agent.py's existing
        except Exception handler turns into a 'planner_error' escalation.
        """
        responses = [_tool_use_response("write_record", {})] * 8
        client = FakeBedrockClient(responses)
        planner = BedrockPlanner(
            model_id="m", region=REGION, client=client, max_retries=0, max_total_calls=2
        )
        store = DynamoDBStore(table_name=dynamo_table, region=REGION)
        appointment = demo.make_synthetic_appointment("TEST-BUDGET", demo.SCENARIO_A_PAYER_ID)

        record = demo.run_scenario(appointment, planner, MockPMClient(), store)

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "planner_error"
        assert planner.call_count == 2  # budget enforced, never exceeded
