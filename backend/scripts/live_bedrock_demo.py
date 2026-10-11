#!/usr/bin/env python3
"""Judge-friendly, real-time narrated live demo: real BedrockPlanner + real
StediEligibilityClient (Stedi's own documented Ameritas test-mode mock,
payer AMTAS00425 — identical to scripts/stedi_smoke_test.py's mock, not
invented here) + SimulatedPhoneClient + the real, unmodified guard/
validator/calculator logic in agent.py + a real DynamoDBStore write to
`coverage-agent-cases`.

This reuses scripts/e2e_integration_demo.py's build_case_agent/build_report/
print_report and scripts/stedi_smoke_test.py's Stedi mock constants — it is
a thin narrating wrapper around existing, already-reviewed code paths, not
a reimplementation of any of them. The four Narrating* classes below each
wrap one real interface (Planner/PayerClient/PhoneClient/Store) and print a
labeled line immediately before/after delegating to the real object,
unchanged — they never alter a tool call, a response, or a record, and
never retry or substitute a fallback. Every printed line reports something
the real run already did; nothing here invents a tool call or reasoning.

Labels printed, matching exactly what each one is:
  BEDROCK MODEL DECISION   — a real bedrock-runtime Converse call choosing
                              the next tool (or, derived from the previous
                              turn's own recorded outcome, the validator/
                              write-back result that led to this turn)
  EXTERNAL STEDI TEST API   — a real HTTPS call to Stedi's test-mode API
  SIMULATED INSURER CALL    — SimulatedPhoneClient (never a real call)
  DETERMINISTIC VALIDATOR   — validator.py's field-by-field comparison
                              result, exactly as agent.py already recorded
                              it (derived from context.history, not
                              re-run or guessed here)
  DYNAMODB PERSISTENCE      — a real DynamoDB PutItem to coverage-agent-cases

DO NOT RUN without explicit approval — this makes real, billed Bedrock
calls, a real Stedi test-mode HTTPS call, and writes to the real DynamoDB
table `coverage-agent-cases` (same table scripts/e2e_integration_demo.py
writes to; never the public demo table).

CONFIRMATION GATES (fails closed, reusing the exact existing gates rather
than inventing a new one — see stedi_smoke_test.py / e2e_integration_demo.py):
    E2E_LIVE_CONFIRM=true   (Bedrock + DynamoDB)
    STEDI_TEST_MODE=true    (Stedi)
Both absent, false, or unparseable refuse to run. STEDI_API_KEY must also
be set (never printed; see config.py/.env — Settings loads it, this script
never reads the raw env var directly).

Usage (from backend/, with the venv active):
    AWS_PROFILE=coverage-agent-dev E2E_LIVE_CONFIRM=true STEDI_TEST_MODE=true \\
        python scripts/live_bedrock_demo.py
"""

from __future__ import annotations

import os
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

_BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND_DIR / "src"))
sys.path.insert(0, str(_BACKEND_DIR / "scripts"))

import e2e_integration_demo as e2e  # noqa: E402
import httpx  # noqa: E402
import stedi_smoke_test as stedi_smoke  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from coverage_agent.config import Settings  # noqa: E402
from coverage_agent.models import (  # noqa: E402
    Appointment,
    CaseRecord,
    DataSourceType,
    ModelBrief,
)
from coverage_agent.payer_client import (  # noqa: E402
    DEFAULT_STEDI_BASE_URL,
    EligibilityResponse,
    HttpxClientAdapter,
    PayerClient,
    StediEligibilityClient,
)
from coverage_agent.phone.verifier import (  # noqa: E402
    PhoneCheckResult,
    PhoneClient,
    SimulatedPhoneClient,
)
from coverage_agent.planner import BedrockPlanner, CaseContext, Planner  # noqa: E402
from coverage_agent.pm_client import MockPMClient  # noqa: E402
from coverage_agent.store import DynamoDBStore, Store  # noqa: E402

PHONE_FIXTURES_DIR = str(_BACKEND_DIR / "fixtures" / "phone")
_MOCK_PAYER_ID = stedi_smoke._MOCK_PAYER_ID  # "AMTAS00425" — Stedi's own mock, not ours


def _ts() -> str:
    return time.strftime("%H:%M:%S")


def _narrate(label: str, text: str) -> None:
    print(f"[{_ts()}] {label:<24} {text}")


class NarratingPlanner(Planner):
    """Delegates every decision to the real planner unchanged; prints a
    labeled line before/after. Also derives a DETERMINISTIC VALIDATOR /
    DYNAMODB PERSISTENCE line from context.history[-1] — the previous
    turn's own already-recorded outcome, per agent.py's history.append
    calls (agent.py:320,328,355) — never re-run, re-validated, or guessed
    here.
    """

    def __init__(self, inner: Planner):
        self._inner = inner
        self.source_label = inner.source_label

    def next_action(self, context: CaseContext) -> Any:
        if context.history:
            last = context.history[-1]
            tool = last.get("tool")
            summary = last.get("outcome_summary", last.get("outcome", "?"))
            if tool == "submit_coverage":
                _narrate(
                    "DETERMINISTIC VALIDATOR",
                    f"code compared the model's submitted reading against the "
                    f"authoritative source -> {summary}",
                )
            elif tool == "write_record":
                _narrate(
                    "DYNAMODB PERSISTENCE",
                    f"patient estimate computed in plain code, record written -> {summary}",
                )
        _narrate("BEDROCK MODEL DECISION", "invoking bedrock-runtime Converse for the next tool...")
        call = self._inner.next_action(context)
        tool_name = getattr(call.tool, "value", call.tool)
        _narrate(
            "BEDROCK MODEL DECISION", f"model chose: {tool_name} (arguments: {call.arguments})"
        )
        return call


class NarratingPayerClient(PayerClient):
    """Delegates to the real PayerClient unchanged. label is supplied by
    the caller so this script is honest about which one is actually
    running (StediEligibilityClient vs. FixtureClient) rather than always
    claiming "EXTERNAL STEDI TEST API".
    """

    def __init__(self, inner: PayerClient, label: str):
        self._inner = inner
        self._label = label

    def check_eligibility(self, appointment: Appointment) -> EligibilityResponse:
        _narrate(self._label, f"calling check_eligibility for payer {appointment.payer_id}...")
        result = self._inner.check_eligibility(appointment)
        _narrate(self._label, f"response classified as: {result.outcome.value}")
        return result


class NarratingPhoneClient(PhoneClient):
    def __init__(self, inner: PhoneClient):
        self._inner = inner

    def verify(self, brief: ModelBrief) -> PhoneCheckResult:
        _narrate("SIMULATED INSURER CALL", f"placing simulated call for payer {brief.payer_id}...")
        result = self._inner.verify(brief)
        outcome = "ok" if result.success else f"failed ({result.failure_reason})"
        _narrate("SIMULATED INSURER CALL", f"call outcome: {outcome}")
        return result


class NarratingStore(Store):
    def __init__(self, inner: Store, table_name: str):
        self._inner = inner
        self._table_name = table_name

    def put(self, record: CaseRecord) -> None:
        _narrate("DYNAMODB PERSISTENCE", f"PutItem {record.appt_id} -> table {self._table_name}...")
        self._inner.put(record)
        _narrate(
            "DYNAMODB PERSISTENCE", "write confirmed by DynamoDBStore.put (no exception raised)"
        )

    def get(self, appt_id: str) -> CaseRecord | None:
        return self._inner.get(appt_id)

    def list_all(self) -> list[CaseRecord]:
        return self._inner.list_all()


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

    e2e_confirmed = os.environ.get("E2E_LIVE_CONFIRM", "").strip().lower() in ("true", "1", "yes")
    if not e2e_confirmed:
        print(
            "Refusing to run: E2E_LIVE_CONFIRM is not set to true. This makes "
            "real, billed Bedrock calls and writes to the real DynamoDB table "
            "'coverage-agent-cases' (see this script's module docstring).",
            file=sys.stderr,
        )
        return 1
    if settings.stedi_test_mode is not True:
        print(
            "Refusing to run: STEDI_TEST_MODE is not explicitly set to true. "
            "This script makes one real HTTPS call to Stedi's test-mode mock "
            "data (see this script's module docstring).",
            file=sys.stderr,
        )
        return 1
    if not settings.stedi_api_key:
        print("STEDI_API_KEY is not set.", file=sys.stderr)
        return 1
    if not settings.bedrock_model_id:
        print("No bedrock_model_id configured.", file=sys.stderr)
        return 1

    print("=" * 72)
    print("LIVE DEMO — real Bedrock + real Stedi (test-mode) + simulated phone")
    print("=" * 72)
    print(f"  Model id  : {settings.bedrock_model_id}")
    print(f"  AWS region: {settings.aws_region}")
    print(f"  AWS profile: {settings.aws_profile or '(boto3 default chain)'}")
    print(f"  Stedi     : {settings.stedi_base_url or DEFAULT_STEDI_BASE_URL} (TEST MODE)")
    print(f"  Payer     : {_MOCK_PAYER_ID} (Stedi's own documented Ameritas dental mock)")
    print(f"  DynamoDB  : coverage-agent-cases ({settings.aws_region})")
    print("  Phone     : SimulatedPhoneClient (never a real call)")
    print()

    appt_id = f"E2E-LIVE-BEDROCK-DEMO-{uuid4().hex[:8]}"
    appointment = Appointment(
        appt_id=appt_id,
        payer_id=_MOCK_PAYER_ID,
        procedure_codes=["D7140"],
        visit_date=date.today(),
        procedure_fee=200.0,
        patient_name=stedi_smoke._MOCK_SUBSCRIBER_NAME,
        patient_dob=stedi_smoke._MOCK_SUBSCRIBER_DOB,
        member_id=stedi_smoke._MOCK_MEMBER_ID,
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )

    real_planner = BedrockPlanner(
        model_id=settings.bedrock_model_id,
        region=settings.aws_region,
        profile_name=settings.aws_profile,
        max_tokens=settings.bedrock_max_tokens,
        timeout_seconds=settings.bedrock_timeout_seconds,
        max_retries=settings.bedrock_max_retries,
        max_total_calls=8,
    )
    http_client = httpx.Client()
    real_payer_client = StediEligibilityClient(
        http_client=HttpxClientAdapter(http_client),
        api_key=settings.stedi_api_key,
        clinic_npi=stedi_smoke._MOCK_PROVIDER_NPI,
        clinic_name="unused — provider_name override below takes precedence",
        base_url=settings.stedi_base_url or DEFAULT_STEDI_BASE_URL,
        timeout_seconds=settings.stedi_timeout_seconds,
        max_retries=0,
        provider_name=stedi_smoke._MOCK_PROVIDER_NAME,
        include_service_date=False,
    )
    real_phone_client = SimulatedPhoneClient(PHONE_FIXTURES_DIR)
    pm_client = MockPMClient()
    real_store = DynamoDBStore(
        table_name=e2e.LIVE_TABLE_NAME,
        region=settings.aws_region,
        profile_name=settings.aws_profile,
    )

    planner = NarratingPlanner(real_planner)
    payer_client = NarratingPayerClient(real_payer_client, "EXTERNAL STEDI TEST API")
    phone_client = NarratingPhoneClient(real_phone_client)
    store = NarratingStore(real_store, e2e.LIVE_TABLE_NAME)

    try:
        record = e2e.run_scenario(
            appointment, planner, pm_client, store, payer_client, phone_client
        )
    except Exception as exc:  # noqa: BLE001 - report any failure, never crash or retry
        print(f"\nLIVE DEMO FAILED: {type(exc).__name__}: {exc}")
        print(f"  Bedrock calls made before failure: {real_planner.call_count}")
        return 1
    finally:
        http_client.close()

    print()
    print("=" * 72)
    report = e2e.build_report("Live Bedrock demo", record, pm_client, real_store, real_planner)
    e2e.print_report(report)
    print("\nLIVE DEMO COMPLETE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
