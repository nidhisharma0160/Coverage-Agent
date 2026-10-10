#!/usr/bin/env python3
"""Explicit, one-shot live connectivity smoke test for BedrockPlanner
(Phase 4). Makes exactly ONE real Bedrock Converse call, with a synthetic,
PHI-free case brief and empty history (the same shape agent.py sends on a
case's very first turn), then reports the tool Bedrock chose.

DO NOT RUN without explicit approval — this is a real, billed Bedrock
invocation (tiny: one short prompt, a few hundred output tokens at most,
well under a cent at Claude 3 Haiku's published pricing — see the Phase 4
report for the estimate — but real money, not free like Bedrock's
list-foundation-models control-plane discovery).

CONFIRMATION GATE (fails closed): requires BEDROCK_SMOKE_TEST_CONFIRM=true
in the environment, exactly like STEDI_TEST_MODE gates stedi_smoke_test.py.
Absent, false, or unparseable all refuse to run.

This is a connectivity/tool-choice check ONLY:
  - It sends only a synthetic ModelBrief (appt_id/payer_id/procedure_codes/
    visit_date) and an empty history — never patient name, DOB, member ID,
    or any API key. The exact JSON payload sent is printed below so this
    is verifiable, not just asserted.
  - It never constructs a CaseAgent, PMClient, or Store. The tool Bedrock
    chooses is printed for inspection only — nothing is executed, nothing
    is written back, no case record is created.

Usage (from backend/, with the venv active):
    AWS_PROFILE=coverage-agent-dev BEDROCK_SMOKE_TEST_CONFIRM=true \\
        python scripts/bedrock_smoke_test.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pydantic import ValidationError  # noqa: E402

from coverage_agent.config import Settings  # noqa: E402
from coverage_agent.models import ModelBrief, ToolName  # noqa: E402
from coverage_agent.planner import (  # noqa: E402
    BedrockPlanner,
    CaseContext,
    _extract_tool_use,  # reusing the planner's own parsing, not duplicating it
    _validate_tool_use,
)

_SYNTHETIC_APPT_ID = "SMOKE-TEST-1"
_SYNTHETIC_PAYER_ID = "CIGNA_OK_COMPLETE"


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

    confirmed = os.environ.get("BEDROCK_SMOKE_TEST_CONFIRM", "").strip().lower()
    if confirmed not in ("true", "1", "yes"):
        print(
            "Refusing to run: BEDROCK_SMOKE_TEST_CONFIRM is not set to true. "
            "This makes one real, billed Bedrock call and requires explicit "
            "out-of-band confirmation (see this script's module docstring).",
            file=sys.stderr,
        )
        return 1

    brief = ModelBrief(
        appt_id=_SYNTHETIC_APPT_ID,
        payer_id=_SYNTHETIC_PAYER_ID,
        procedure_codes=["D7140"],
        visit_date=date.today(),
    )
    context = CaseContext(brief=brief, history=[])

    sent_payload = {
        "brief": {
            "appt_id": brief.appt_id,
            "payer_id": brief.payer_id,
            "procedure_codes": brief.procedure_codes,
            "visit_date": brief.visit_date.isoformat(),
        },
        "history": context.history,
    }

    print("Live Bedrock smoke test — ONE real Converse call.")
    print(f"  Model id     : {settings.bedrock_model_id}")
    print(f"  Region       : {settings.aws_region}")
    print(f"  Profile      : {settings.aws_profile or '(boto3 default chain)'}")
    print(f"  Max tokens   : {settings.bedrock_max_tokens}")
    print()
    print("  Exact JSON payload being sent (PHI-free by construction):")
    print(f"    {json.dumps(sent_payload)}")
    print()

    planner = BedrockPlanner(
        model_id=settings.bedrock_model_id,
        region=settings.aws_region,
        profile_name=settings.aws_profile,
        max_tokens=settings.bedrock_max_tokens,
        timeout_seconds=settings.bedrock_timeout_seconds,
        max_retries=settings.bedrock_max_retries,
    )

    started = time.monotonic()
    try:
        client = planner._get_client()  # noqa: SLF001 - smoke test needs the raw response for reporting
        request = planner._build_request(context)  # noqa: SLF001
        response = client.converse(**request)
    except Exception as exc:  # noqa: BLE001 - report any failure, never crash the script
        print(f"\nSMOKE TEST FAILED: Bedrock call raised {type(exc).__name__}: {exc}")
        return 1
    elapsed_ms = round((time.monotonic() - started) * 1000)

    tool_use = _extract_tool_use(response)
    usage = response.get("usage", {})

    print(f"  Elapsed      : {elapsed_ms} ms")
    print(f"  stopReason   : {response.get('stopReason')}")
    print(f"  Token usage  : input={usage.get('inputTokens')} output={usage.get('outputTokens')}")

    if tool_use is None:
        print("\nSMOKE TEST: model did not produce a tool call (no benefit field data sent).")
        print("  Raw output.message.content (truncated):")
        content = response.get("output", {}).get("message", {}).get("content", [])
        print(f"    {str(content)[:500]}")
        return 1

    call = _validate_tool_use(tool_use.get("name"), tool_use.get("input"))
    is_legal = isinstance(call.tool, ToolName)
    print(f"  Tool chosen  : {tool_use.get('name')!r} with input {tool_use.get('input')!r}")
    print(f"  Passes strict action schema: {is_legal}")
    print()
    print(
        "  Write-back   : NONE PERFORMED — this script never constructs a "
        "CaseAgent, PMClient, or Store. The tool above was chosen by the "
        "model and parsed/validated here for inspection only; nothing was "
        "executed."
    )

    if not is_legal:
        print(
            f"\nSMOKE TEST: model's tool call failed the strict action schema ({call.tool}). "
            "This is a safe, expected outcome if it happens — agent.py would turn this "
            "into a turn-consuming guard rejection, never a crash."
        )
        return 1

    print("\nSMOKE TEST PASSED: Bedrock call succeeded and chose a schema-legal tool.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
