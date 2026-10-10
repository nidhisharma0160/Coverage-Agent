#!/usr/bin/env python3
"""Explicit, one-shot live connectivity smoke test for StediEligibilityClient
(Phase 3). Makes exactly ONE real HTTPS request to Stedi's redesigned JSON
Real-Time Eligibility Check API, using Stedi's own documented dental mock
subscriber (Ameritas, payer id AMTAS00425) — not a real patient, not a real
payer interaction. See:
    https://www.stedi.com/docs/healthcare/api-reference/mock-requests-eligibility-checks
    https://www.stedi.com/docs/healthcare/send-eligibility-checks

DO NOT RUN without explicit approval (per CLAUDE.md / the Phase 3 scope
boundary) — this is the only script in this repo that opens a real socket
to Stedi. Every other test and demo in this repo is offline/fixture-driven.

TEST-MODE ISOLATION (fails closed):
  This script refuses to run unless STEDI_TEST_MODE is set to exactly
  "true"/"1"/"yes" in the environment or backend/.env. There is no
  documented, verifiable way to tell a Stedi test-mode key from a
  production key by inspecting the key string itself, so this script does
  not try to guess — it requires the operator to explicitly confirm
  test-mode out of band, and treats absence OR anything that doesn't parse
  as a clean boolean as "not confirmed" (fail closed, never fail open).

  This is a connectivity/classification check ONLY:
    - It sends Stedi's own documented synthetic mock subscriber, never a
      real patient's data.
    - It never constructs a CaseAgent, PMClient, or Store, and therefore
      performs NO financial write-back and creates NO patient record,
      regardless of what Stedi returns.
    - A classification of OK here is evidence that the live call completed
      and parsed — it is NOT, on its own, verified financial evidence; the
      benefit-field report below exists specifically to show how much (or
      how little) of the benefit is actually known from this one call.

Requirements before running:
  1. A Stedi TEST-mode API key (Developer Settings -> API keys -> Mode:
     Test -> Generate). A production key will be REJECTED by Stedi for mock
     requests, and the inverse: mock requests require a test key. This
     script cannot verify which mode your key is — that is the operator's
     responsibility, confirmed via STEDI_TEST_MODE below.
  2. STEDI_API_KEY and STEDI_TEST_MODE=true set in the environment or
     backend/.env (never passed on the command line, never logged).

Usage (from backend/, with the venv active):
    STEDI_API_KEY=st-test-... STEDI_TEST_MODE=true python scripts/stedi_smoke_test.py

Exit code is 0 only if the call completed and Stedi's documented mock
benefit data (ACTIVE_COVERAGE) was correctly classified as OK — any other
outcome (auth failure, rejection, garbage, timeout, etc.) exits 1.
"""

from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from coverage_agent.config import Settings  # noqa: E402
from coverage_agent.models import Appointment, DataSourceType, EligibilityOutcome  # noqa: E402
from coverage_agent.payer_client import (  # noqa: E402
    DEFAULT_STEDI_BASE_URL,
    EligibilityResponse,
    HttpxClientAdapter,
    StediEligibilityClient,
)
from coverage_agent.validator import (  # noqa: E402
    ConflictingPayerDataError,
    MalformedPayerResponseError,
    extract_authoritative,
)

# Stedi's documented Ameritas dental mock — exact values required by Stedi's
# mock-matching logic (re-verified against the docs page linked above).
# Synthetic test data only; "Plaque Penguin"/"Falcon Dent" are Stedi's own
# published mock names, not invented here.
_MOCK_PAYER_ID = "AMTAS00425"
_MOCK_PROVIDER_NPI = "1999999984"
_MOCK_PROVIDER_NAME = {"person": {"firstName": "Plaque", "lastName": "Penguin"}}
_MOCK_SUBSCRIBER_NAME = "Falcon Dent"
_MOCK_SUBSCRIBER_DOB = date(1985, 6, 7)
_MOCK_MEMBER_ID = "007007007"

_BENEFIT_FIELDS = (
    "active",
    "covered",
    "coinsurance_percent",
    "deductible_remaining",
    "annual_max_remaining",
)


def _load_settings() -> Settings | None:
    """Fail closed: any ValidationError (e.g. STEDI_TEST_MODE set to an
    unparseable string like "maybe") is treated as "test mode not
    confirmed," never as a crash and never as a silent pass-through.
    """
    try:
        return Settings()
    except ValidationError as exc:
        print(
            "Could not load configuration — treating as test mode NOT confirmed "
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

    if settings.stedi_test_mode is not True:
        print(
            "Refusing to run: STEDI_TEST_MODE is not explicitly set to true. "
            "This script only ever talks to Stedi's test-mode mock data, and "
            "requires that to be confirmed out of band (see this script's "
            "module docstring) rather than guessed from the API key's format.",
            file=sys.stderr,
        )
        return 1

    if not settings.stedi_api_key:
        print(
            "STEDI_API_KEY is not set. Create a Stedi TEST-mode API key and set it "
            "in the environment or backend/.env before running this script.",
            file=sys.stderr,
        )
        return 1

    base_url = settings.stedi_base_url or DEFAULT_STEDI_BASE_URL
    print("Live Stedi smoke test — ONE real HTTPS request, TEST-mode mock data only.")
    print(f"  Endpoint : {base_url}")
    print(f"  Payer    : {_MOCK_PAYER_ID} (Stedi-documented Ameritas dental mock)")
    print("  Patient  : Stedi's own published synthetic mock subscriber")
    print("  Write-back: NONE — no CaseAgent, PMClient, or Store is constructed below.")
    print()

    http_client = httpx.Client()
    client = StediEligibilityClient(
        http_client=HttpxClientAdapter(http_client),
        api_key=settings.stedi_api_key,
        clinic_npi=_MOCK_PROVIDER_NPI,
        clinic_name="unused — provider_name override below takes precedence",
        base_url=base_url,
        timeout_seconds=settings.stedi_timeout_seconds,
        max_retries=0,
        provider_name=_MOCK_PROVIDER_NAME,
        include_service_date=False,  # Stedi's published mock example omits this field
    )

    appointment = Appointment(
        appt_id="SMOKE-TEST-1",
        payer_id=_MOCK_PAYER_ID,
        procedure_codes=["D7140"],
        visit_date=date.today(),
        procedure_fee=0.0,
        patient_name=_MOCK_SUBSCRIBER_NAME,
        patient_dob=_MOCK_SUBSCRIBER_DOB,
        member_id=_MOCK_MEMBER_ID,
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )

    started = time.monotonic()
    try:
        result = client.check_eligibility(appointment)
    finally:
        http_client.close()
    elapsed_ms = round((time.monotonic() - started) * 1000)

    _print_report(result, elapsed_ms)

    if result.outcome == EligibilityOutcome.OK:
        print("\nSMOKE TEST PASSED: live Stedi call succeeded and parsed as OK.")
        return 0

    print(
        "\nSMOKE TEST DID NOT REACH 'OK'. If this is AUTH_FAILURE, double-check "
        "STEDI_API_KEY is a TEST-mode key. If this is REJECTED/GARBAGE, the "
        "request may not exactly match what Stedi's Ameritas mock expects — "
        "see this script's module docstring and the Phase 3 report's "
        "'unresolved API assumptions'."
    )
    return 1


def _print_report(result: EligibilityResponse, elapsed_ms: int) -> None:
    """Requirement: an explicit report covering HTTP outcome, whether Stedi
    accepted the request, whether the response structure matched
    expectations, the classified outcome, which benefit fields remain
    unknown, and confirmation that no financial write-back occurred.
    """
    outcome = result.outcome
    http_status = result.http_status
    schema_shape = result.schema_shape
    raw_payload = result.raw_payload

    accepted = http_status is not None and http_status not in (401, 403, 429) and http_status < 500
    structure_matched = schema_shape in ("plans", "errors")

    status_text = http_status if http_status is not None else "(no response — transport failure)"
    print("\n--- Smoke test report -------------------------------------------")
    print(f"  HTTP status             : {status_text}")
    print(f"  Elapsed                 : {elapsed_ms} ms")
    print(f"  Stedi accepted request  : {accepted}")
    print(f"  Response structure      : {schema_shape!r} (matched expected: {structure_matched})")
    print(f"  Classified outcome      : {outcome.value}")

    print("  Benefit fields known/unknown:")
    if outcome == EligibilityOutcome.OK and isinstance(raw_payload, dict):
        try:
            benefit = extract_authoritative(raw_payload, ["D7140"])
        except (MalformedPayerResponseError, ConflictingPayerDataError) as exc:
            print(f"    (could not extract — {type(exc).__name__}: {exc})")
        else:
            for field in _BENEFIT_FIELDS:
                value = getattr(benefit, field)
                print(f"    {field:<22}: {'UNKNOWN (None)' if value is None else value}")
    else:
        print("    (no benefit data parsed — outcome was not OK)")

    print(
        "  Financial write-back    : NONE PERFORMED — this script never "
        "constructs a CaseAgent, PMClient, or Store; it only calls "
        "StediEligibilityClient.check_eligibility() and prints the result."
    )
    print(
        "  Verified financial evidence: NO — a test-mode OK classification "
        "is a connectivity/parsing check, not production-verified coverage; "
        "the benefit fields above are the actual, honest extent of what is "
        "known from this one call."
    )
    print("-------------------------------------------------------------------")


if __name__ == "__main__":
    raise SystemExit(main())
