#!/usr/bin/env python3
"""Phase 5A: end-to-end integration — BedrockPlanner + CaseAgent (existing,
unmodified guards) + FixtureClient + SimulatedPhoneClient + validator.py/
calculator.py (existing, unmodified) + DynamoDBStore + MockPMClient, driving
one complete synthetic case through the real, wired-together pipeline.

This module's functions are shared by:
  - tests/test_e2e_integration_demo.py — the offline harness: drives all
    three scenarios through this exact code with a FakeBedrockClient and a
    moto-backed DynamoDBStore. Run that (via pytest) before ever running
    this script live.
  - This script's __main__ entry point — the ONE authorized live action:
    Scenario A only, real Bedrock + real DynamoDB, FixtureClient + simulated
    phone (no live Stedi, no live Polly, no real insurer).

DO NOT RUN without explicit approval — this makes real, billed Bedrock
calls and writes to the real DynamoDB table `coverage-agent-cases`.

CONFIRMATION GATE (fails closed): requires E2E_LIVE_CONFIRM=true in the
environment. Absent, false, or unparseable all refuse to run.

Usage (from backend/, with the venv active):
    AWS_PROFILE=coverage-agent-dev E2E_LIVE_CONFIRM=true \\
        python scripts/e2e_integration_demo.py
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pydantic import ValidationError  # noqa: E402

from coverage_agent.agent import CaseAgent  # noqa: E402
from coverage_agent.config import Settings  # noqa: E402
from coverage_agent.models import (  # noqa: E402
    Appointment,
    CaseRecord,
    DataSourceType,
)
from coverage_agent.payer_client import FixtureClient, PayerClient  # noqa: E402
from coverage_agent.phone.verifier import PhoneClient, SimulatedPhoneClient  # noqa: E402
from coverage_agent.planner import BedrockPlanner, Planner  # noqa: E402
from coverage_agent.pm_client import MockPMClient, PMClient  # noqa: E402
from coverage_agent.store import DynamoDBStore, Store  # noqa: E402

_BACKEND_DIR = Path(__file__).resolve().parents[1]
STEDI_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "stedi")
PHONE_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "phone")

# Scenario A/B reuse the exact fixture pairs already proven in Phase 2's
# demo_phone_call.py — not new fixtures invented for this phase.
# A: electronic incomplete -> phone "ok", complete+consistent benefits.
SCENARIO_A_PAYER_ID = "TENVORA_INSURANCE_INCOMPLETE"
# B: electronic unsupported -> phone "rep_refused".
SCENARIO_B_PAYER_ID = "BREVANTA_INSURANCE_UNSUPPORTED"

LIVE_TABLE_NAME = "coverage-agent-cases"


def make_synthetic_appointment(scenario_tag: str, payer_id: str) -> Appointment:
    """Unique synthetic appt_id per call (Phase 5A safety requirement:
    'use unique synthetic appointment IDs to avoid DynamoDB conflicts') —
    DynamoDBStore.put() would otherwise raise CaseVersionConflictError on
    a second run with a different outcome for the same id.
    """
    appt_id = f"E2E-{scenario_tag}-{uuid4().hex[:8]}"
    return Appointment(
        appt_id=appt_id,
        payer_id=payer_id,
        procedure_codes=["D7140"],
        visit_date=date.today(),
        procedure_fee=200.0,
        patient_name="Synthetic Patient",
        patient_dob=date(1990, 1, 1),
        member_id="SYN-DEMO-0001",
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )


def build_case_agent(
    planner: Planner,
    pm_client: PMClient,
    store: Store,
    payer_client: PayerClient | None = None,
    phone_client: PhoneClient | None = None,
) -> CaseAgent:
    return CaseAgent(
        planner=planner,
        payer_client=payer_client or FixtureClient(STEDI_FIXTURES_DIR),
        phone_client=phone_client or SimulatedPhoneClient(PHONE_FIXTURES_DIR),
        pm_client=pm_client,
        store=store,
    )


def run_scenario(
    appointment: Appointment,
    planner: Planner,
    pm_client: PMClient,
    store: Store,
    payer_client: PayerClient | None = None,
    phone_client: PhoneClient | None = None,
) -> CaseRecord:
    agent = build_case_agent(planner, pm_client, store, payer_client, phone_client)
    return agent.run_case(appointment)


@dataclass
class ScenarioReport:
    label: str
    appt_id: str
    tool_sequence: list[str] = field(default_factory=list)
    final_status: str = ""
    escalation_code: str | None = None
    disputed_fields: list[str] = field(default_factory=list)
    patient_portion_amount: str | None = None
    patient_portion_basis: str | None = None
    pm_write_back_occurred: bool = False
    dynamodb_persisted: bool = False
    dynamodb_matches_record: bool = False
    bedrock_call_count: int | None = None
    bedrock_input_tokens: int | None = None
    bedrock_output_tokens: int | None = None
    error: str | None = None


def build_report(
    label: str,
    record: CaseRecord,
    pm_client: PMClient,
    store: Store,
    planner: Planner,
) -> ScenarioReport:
    report = ScenarioReport(label=label, appt_id=record.appt_id)
    report.tool_sequence = [f"turn {t.turn}: {t.outcome_summary}" for t in record.trace]
    report.final_status = record.status.value

    if record.escalation is not None:
        report.escalation_code = record.escalation.code
        report.disputed_fields = record.escalation.disputed_fields

    if record.patient_portion is not None:
        report.patient_portion_amount = str(record.patient_portion.amount)
        report.patient_portion_basis = record.patient_portion.basis

    pm_written = getattr(pm_client, "written", None)
    if isinstance(pm_written, list):
        report.pm_write_back_occurred = any(r.appt_id == record.appt_id for r in pm_written)

    persisted = store.get(record.appt_id)
    report.dynamodb_persisted = persisted is not None
    report.dynamodb_matches_record = persisted is not None and (
        persisted.model_dump(mode="json") == record.model_dump(mode="json")
    )

    if isinstance(planner, BedrockPlanner):
        report.bedrock_call_count = planner.call_count
        report.bedrock_input_tokens = planner.total_input_tokens
        report.bedrock_output_tokens = planner.total_output_tokens

    return report


def print_report(report: ScenarioReport) -> None:
    print(f"\n--- {report.label} ({report.appt_id}) ---")
    print("  Tool sequence:")
    for line in report.tool_sequence:
        print(f"    {line}")
    print(f"  Final status        : {report.final_status}")
    if report.escalation_code:
        print(f"  Escalation code      : {report.escalation_code}")
    if report.disputed_fields:
        print(f"  Disputed fields      : {report.disputed_fields}")
    if report.patient_portion_amount is not None:
        print(f"  Patient portion      : ${report.patient_portion_amount}")
        print(f"  Basis                : {report.patient_portion_basis}")
    print(f"  PM write-back        : {report.pm_write_back_occurred}")
    print(f"  DynamoDB persisted   : {report.dynamodb_persisted}")
    print(f"  DynamoDB matches     : {report.dynamodb_matches_record}")
    if report.bedrock_call_count is not None:
        print(f"  Bedrock calls        : {report.bedrock_call_count}")
        print(
            f"  Bedrock tokens       : input={report.bedrock_input_tokens} "
            f"output={report.bedrock_output_tokens}"
        )
    if report.error:
        print(f"  ERROR                : {report.error}")


def _load_settings() -> Settings | None:
    try:
        return Settings()
    except ValidationError as exc:
        print(
            "Could not load configuration — treating as NOT confirmed "
            "(failing closed). Validation error (no secret values included):",
            file=sys.stderr,
        )
        for error in exc.errors():
            print(f"  - {error['loc']}: {error['msg']}", file=sys.stderr)
        return None


def main() -> int:
    settings = _load_settings()
    if settings is None:
        return 1

    confirmed = os.environ.get("E2E_LIVE_CONFIRM", "").strip().lower()
    if confirmed not in ("true", "1", "yes"):
        print(
            "Refusing to run: E2E_LIVE_CONFIRM is not set to true. This makes "
            "real, billed Bedrock calls and writes to the real DynamoDB table "
            f"{LIVE_TABLE_NAME!r} (see this script's module docstring).",
            file=sys.stderr,
        )
        return 1

    if not settings.bedrock_model_id:
        print("No bedrock_model_id configured.", file=sys.stderr)
        return 1

    print("Phase 5A live integration run — Scenario A ONLY.")
    print(f"  Model id  : {settings.bedrock_model_id}")
    print(f"  Region    : {settings.aws_region}")
    print(f"  Profile   : {settings.aws_profile or '(boto3 default chain)'}")
    print(f"  Table     : {LIVE_TABLE_NAME}")
    print("  Stedi     : FixtureClient (no live Stedi call)")
    print("  Phone     : SimulatedPhoneClient (no live Polly, no real insurer)")
    print()

    appointment = make_synthetic_appointment("LIVE-A", SCENARIO_A_PAYER_ID)

    planner = BedrockPlanner(
        model_id=settings.bedrock_model_id,
        region=settings.aws_region,
        profile_name=settings.aws_profile,
        max_tokens=settings.bedrock_max_tokens,
        timeout_seconds=settings.bedrock_timeout_seconds,
        max_retries=settings.bedrock_max_retries,
        max_total_calls=8,  # strict overall budget: at most MAX_TURNS calls for this one case
    )
    pm_client = MockPMClient()
    store = DynamoDBStore(
        table_name=LIVE_TABLE_NAME, region=settings.aws_region, profile_name=settings.aws_profile
    )

    try:
        record = run_scenario(appointment, planner, pm_client, store)
    except Exception as exc:  # noqa: BLE001 - report any failure, never crash or retry
        print(f"\nLIVE RUN FAILED: {type(exc).__name__}: {exc}")
        print(f"  Bedrock calls made before failure: {planner.call_count}")
        return 1

    report = build_report("Scenario A (LIVE)", record, pm_client, store, planner)
    print_report(report)
    print("\nLIVE RUN COMPLETE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
