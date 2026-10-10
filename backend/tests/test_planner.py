"""TDD for planner.OfflinePlanner — the deterministic, no-model planner that
drives the same tool contract a real Bedrock model would (FR-8). Written
before the implementation.

These are unit tests against next_action given constructed history dicts
directly (mirroring exactly what agent.py's _check_eligibility/_phone_insurer/
_submit_coverage produce) — tests/test_offline_end_to_end.py covers the same
logic driven through the full CaseAgent loop against real fixtures.
"""

from __future__ import annotations

from datetime import date

from coverage_agent.models import ModelBrief, ToolName
from coverage_agent.planner import CaseContext, OfflinePlanner


def ctx(history: list[dict[str, object]]) -> CaseContext:
    brief = ModelBrief(
        appt_id="A1", payer_id="X", procedure_codes=["D7140"], visit_date=date(2026, 10, 12)
    )
    return CaseContext(brief=brief, history=history)


COMPLETE_BENEFIT = {
    "active": True,
    "covered": True,
    "coinsurance_percent": 0.8,
    "deductible_remaining": 50.0,
    "annual_max_remaining": 1000.0,
    "copay": None,
    "out_of_pocket_max_remaining": None,
}


class TestFirstTurn:
    def test_empty_history_checks_eligibility(self) -> None:
        planner = OfflinePlanner()
        call = planner.next_action(ctx([]))

        assert call.tool == ToolName.CHECK_ELIGIBILITY
        assert call.arguments == {}


class TestAfterCheckEligibility:
    def test_complete_active_covered_submits_the_exact_benefit_read(self) -> None:
        planner = OfflinePlanner()
        history = [
            {
                "tool": "check_eligibility",
                "outcome": "ok",
                "complete": True,
                "benefit": COMPLETE_BENEFIT,
            }
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.SUBMIT_COVERAGE
        assert call.arguments == COMPLETE_BENEFIT

    def test_incomplete_goes_to_phone(self) -> None:
        planner = OfflinePlanner()
        history = [{"tool": "check_eligibility", "outcome": "ok", "complete": False}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.PHONE_INSURER

    def test_garbage_goes_to_phone(self) -> None:
        planner = OfflinePlanner()
        history = [{"tool": "check_eligibility", "outcome": "garbage", "complete": False}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.PHONE_INSURER

    def test_transient_goes_to_phone(self) -> None:
        planner = OfflinePlanner()
        history = [{"tool": "check_eligibility", "outcome": "transient", "complete": False}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.PHONE_INSURER

    def test_unsupported_goes_to_phone(self) -> None:
        planner = OfflinePlanner()
        history = [{"tool": "check_eligibility", "outcome": "unsupported", "complete": False}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.PHONE_INSURER

    def test_rejected_escalates_directly_without_phone(self) -> None:
        planner = OfflinePlanner()
        history = [{"tool": "check_eligibility", "outcome": "rejected", "complete": False}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE
        assert call.arguments.get("code") == "rejected_member"

    def test_inactive_complete_escalates_directly_without_phone(self) -> None:
        planner = OfflinePlanner()
        inactive_benefit = {**COMPLETE_BENEFIT, "active": False}
        history = [
            {
                "tool": "check_eligibility",
                "outcome": "ok",
                "complete": True,
                "benefit": inactive_benefit,
            }
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE
        assert call.arguments.get("code") == "coverage_inactive"

    def test_non_covered_complete_escalates_directly_without_phone(self) -> None:
        planner = OfflinePlanner()
        excluded_benefit = {**COMPLETE_BENEFIT, "covered": False}
        history = [
            {
                "tool": "check_eligibility",
                "outcome": "ok",
                "complete": True,
                "benefit": excluded_benefit,
            }
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE
        assert call.arguments.get("code") == "non_covered"


class TestAfterPhoneInsurer:
    def test_success_submits_the_phone_benefit(self) -> None:
        planner = OfflinePlanner()
        history: list[dict[str, object]] = [
            {"tool": "check_eligibility", "outcome": "garbage", "complete": False},
            {"tool": "phone_insurer", "outcome": "ok", "benefit": COMPLETE_BENEFIT},
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.SUBMIT_COVERAGE
        assert call.arguments == COMPLETE_BENEFIT

    def test_failure_escalates_with_failure_code(self) -> None:
        planner = OfflinePlanner()
        history: list[dict[str, object]] = [
            {"tool": "check_eligibility", "outcome": "garbage", "complete": False},
            {"tool": "phone_insurer", "outcome": "failed", "failure_code": "hold_timeout"},
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE
        assert call.arguments.get("code") == "hold_timeout"


class TestAfterSubmitCoverage:
    def test_accepted_writes_the_record(self) -> None:
        planner = OfflinePlanner()
        history: list[dict[str, object]] = [
            {
                "tool": "check_eligibility",
                "outcome": "ok",
                "complete": True,
                "benefit": COMPLETE_BENEFIT,
            },
            {"tool": "submit_coverage", "outcome": "accepted"},
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.WRITE_RECORD
        assert call.arguments == {}

    def test_rejected_escalates_as_field_mismatch(self) -> None:
        planner = OfflinePlanner()
        history: list[dict[str, object]] = [
            {
                "tool": "check_eligibility",
                "outcome": "ok",
                "complete": True,
                "benefit": COMPLETE_BENEFIT,
            },
            {"tool": "submit_coverage", "outcome": "rejected"},
        ]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE
        assert call.arguments.get("code") == "field_mismatch"


class TestFallbackIsSafe:
    def test_unrecognized_last_tool_escalates_rather_than_looping(self) -> None:
        planner = OfflinePlanner()
        history: list[dict[str, object]] = [{"tool": "something_unexpected", "outcome": "whatever"}]
        call = planner.next_action(ctx(history))

        assert call.tool == ToolName.ESCALATE


