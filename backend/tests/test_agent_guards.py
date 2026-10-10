"""TDD for agent.py's guard function — the precise, directly-testable core of
every safety rule in CLAUDE.md's "Non-negotiable safety rules" list. Written
before agent.py's implementation.

These are white-box unit tests against check_tool_call_guard and CaseState
directly (no planner, no I/O) for maximum precision; tests/test_agent_integration.py
covers the same rules end-to-end through the full CaseAgent loop with
misbehaving fake planners, per CLAUDE.md's requirement that guard tests use a
misbehaving fake planner, not just the well-behaved OfflinePlanner.
"""

from __future__ import annotations

from decimal import Decimal

from coverage_agent.agent import (
    CaseState,
    _calc_violation_code,
    _is_benefit_complete,
    _resolve_escalation_code,
    check_tool_call_guard,
)
from coverage_agent.calculator import (
    CoverageInactiveError,
    IncompleteBenefitDataError,
    ProcedureNotCoveredError,
)
from coverage_agent.models import AuthoritativeBenefit, EligibilityOutcome, ToolName


def fresh_state(**overrides: object) -> CaseState:
    state = CaseState()
    for key, value in overrides.items():
        setattr(state, key, value)
    return state


class TestCheckEligibilityAlwaysAllowed:
    def test_allowed_on_fresh_state(self) -> None:
        assert check_tool_call_guard(ToolName.CHECK_ELIGIBILITY, {}, fresh_state()) is None

    def test_allowed_even_after_everything_already_happened(self) -> None:
        state = fresh_state(eligibility_attempted=True, locked=True, coverage_validated=True)
        assert check_tool_call_guard(ToolName.CHECK_ELIGIBILITY, {}, state) is None


class TestPhoneInsurerGuard:
    def test_blocked_before_eligibility_attempted(self) -> None:
        violation = check_tool_call_guard(ToolName.PHONE_INSURER, {}, fresh_state())
        assert violation == "phone_before_eligibility"

    def test_blocked_after_rejected_lookup(self) -> None:
        state = fresh_state(
            eligibility_attempted=True, eligibility_outcome=EligibilityOutcome.REJECTED
        )
        violation = check_tool_call_guard(ToolName.PHONE_INSURER, {}, state)
        assert violation == "phone_after_rejected_lookup"

    def test_allowed_after_a_non_rejected_first_attempt(self) -> None:
        state = fresh_state(
            eligibility_attempted=True, eligibility_outcome=EligibilityOutcome.GARBAGE
        )
        assert check_tool_call_guard(ToolName.PHONE_INSURER, {}, state) is None

    def test_blocked_on_second_phone_attempt(self) -> None:
        state = fresh_state(
            eligibility_attempted=True,
            eligibility_outcome=EligibilityOutcome.TRANSIENT,
            phone_attempts=1,
        )
        violation = check_tool_call_guard(ToolName.PHONE_INSURER, {}, state)
        assert violation == "duplicate_phone_attempt"

    def test_allowed_exactly_once_not_blocked_at_zero_attempts(self) -> None:
        state = fresh_state(
            eligibility_attempted=True,
            eligibility_outcome=EligibilityOutcome.UNSUPPORTED,
            phone_attempts=0,
        )
        assert check_tool_call_guard(ToolName.PHONE_INSURER, {}, state) is None


class TestSubmitCoverageGuard:
    def test_blocked_when_locked(self) -> None:
        state = fresh_state(locked=True, authoritative=AuthoritativeBenefit(source="x"))
        violation = check_tool_call_guard(ToolName.SUBMIT_COVERAGE, {}, state)
        assert violation == "case_locked"

    def test_blocked_without_an_authoritative_source(self) -> None:
        state = fresh_state(authoritative=None)
        violation = check_tool_call_guard(ToolName.SUBMIT_COVERAGE, {}, state)
        assert violation == "submit_coverage_without_source"

    def test_allowed_with_a_source_and_not_locked(self) -> None:
        state = fresh_state(authoritative=AuthoritativeBenefit(source="stedi_271"))
        assert check_tool_call_guard(ToolName.SUBMIT_COVERAGE, {}, state) is None


class TestWriteRecordGuard:
    def test_blocked_when_locked(self) -> None:
        state = fresh_state(locked=True, coverage_validated=True)
        violation = check_tool_call_guard(ToolName.WRITE_RECORD, {}, state)
        assert violation == "case_locked"

    def test_blocked_without_validated_coverage(self) -> None:
        state = fresh_state(coverage_validated=False)
        violation = check_tool_call_guard(ToolName.WRITE_RECORD, {}, state)
        assert violation == "write_without_validated_coverage"

    def test_blocked_when_model_supplies_any_argument(self) -> None:
        # The structural guarantee behind CLAUDE.md rule 1: write_record must
        # never accept a dollar amount (or anything else) from the model.
        state = fresh_state(coverage_validated=True)
        violation = check_tool_call_guard(ToolName.WRITE_RECORD, {"amount": 500.0}, state)
        assert violation == "write_record_with_arguments"

    def test_allowed_when_validated_not_locked_and_no_arguments(self) -> None:
        state = fresh_state(coverage_validated=True, locked=False)
        assert check_tool_call_guard(ToolName.WRITE_RECORD, {}, state) is None


class TestEscalateAlwaysAllowed:
    def test_allowed_on_fresh_state(self) -> None:
        assert check_tool_call_guard(ToolName.ESCALATE, {}, fresh_state()) is None

    def test_allowed_when_locked(self) -> None:
        assert check_tool_call_guard(ToolName.ESCALATE, {}, fresh_state(locked=True)) is None

    def test_allowed_mid_phone_sequence(self) -> None:
        state = fresh_state(eligibility_attempted=True, phone_attempts=1)
        assert check_tool_call_guard(ToolName.ESCALATE, {}, state) is None


class TestUnknownToolGuard:
    def test_unrecognized_tool_value_is_rejected(self) -> None:
        violation = check_tool_call_guard("not_a_real_tool", {}, fresh_state())  # type: ignore[arg-type]
        assert violation == "unknown_tool"


class TestIsBenefitComplete:
    def test_non_covered_is_complete_even_without_other_fields(self) -> None:
        benefit = AuthoritativeBenefit(active=True, covered=False, source="stedi_271")
        assert _is_benefit_complete(benefit) is True

    def test_active_with_all_fields_known_is_complete(self) -> None:
        benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            source="stedi_271",
        )
        assert _is_benefit_complete(benefit) is True

    def test_active_missing_a_field_is_incomplete(self) -> None:
        benefit = AuthoritativeBenefit(active=True, covered=True, source="stedi_271")
        assert _is_benefit_complete(benefit) is False


class TestCalcViolationCode:
    def test_coverage_inactive(self) -> None:
        assert _calc_violation_code(CoverageInactiveError()) == "coverage_inactive"

    def test_procedure_not_covered(self) -> None:
        assert _calc_violation_code(ProcedureNotCoveredError()) == "non_covered"

    def test_incomplete_benefit_data(self) -> None:
        assert (
            _calc_violation_code(IncompleteBenefitDataError(missing_fields=["x"]))
            == "incomplete_benefit_data"
        )

    def test_unexpected_exception_type_falls_back(self) -> None:
        assert _calc_violation_code(RuntimeError("other")) == "write_record_error"


class TestResolveEscalationCodeAuthoritativeFailureWins:
    """Phase 5C correction: a model-generated escalate code must never
    override an authoritative upstream failure reason already recorded
    on CaseState (CLAUDE.md rule 9).
    """

    def test_phone_failure_overrides_an_invented_model_code(self) -> None:
        state = fresh_state(phone_failure_code="rep_refused")
        code, rejected = _resolve_escalation_code("unsupported_payer_phone_failed", state)
        assert code == "rep_refused"
        assert rejected == "unsupported_payer_phone_failed"

    def test_phone_failure_overrides_a_different_known_model_code(self) -> None:
        state = fresh_state(phone_failure_code="ivr_dead_end")
        code, rejected = _resolve_escalation_code("hold_timeout", state)
        assert code == "ivr_dead_end"
        assert rejected == "hold_timeout"

    def test_phone_failure_matching_model_code_is_not_flagged_as_overridden(self) -> None:
        state = fresh_state(phone_failure_code="rep_refused")
        code, rejected = _resolve_escalation_code("rep_refused", state)
        assert code == "rep_refused"
        assert rejected is None

    def test_locked_mismatch_overrides_any_model_code(self) -> None:
        state = fresh_state(locked=True)
        code, rejected = _resolve_escalation_code("payer_disagreement", state)
        assert code == "field_mismatch"
        assert rejected == "payer_disagreement"

    def test_rejected_eligibility_overrides_any_model_code(self) -> None:
        state = fresh_state(eligibility_outcome=EligibilityOutcome.REJECTED)
        code, rejected = _resolve_escalation_code("member_not_found", state)
        assert code == "rejected_member"
        assert rejected == "member_not_found"

    def test_system_only_code_is_never_overridden_by_a_stale_phone_failure(self) -> None:
        # turn_limit_exceeded/planner_error/agent_error only ever arrive via
        # run_case's own internal forced calls, never a real model choice —
        # overriding one with an earlier turn's phone failure would misreport
        # why the case actually ended.
        state = fresh_state(phone_failure_code="rep_refused")
        code, rejected = _resolve_escalation_code("turn_limit_exceeded", state)
        assert code == "turn_limit_exceeded"
        assert rejected is None


class TestResolveEscalationCodeWithoutUpstreamAuthority:
    def test_known_model_code_is_trusted_when_nothing_contradicts_it(self) -> None:
        state = fresh_state()
        code, rejected = _resolve_escalation_code("coverage_inactive", state)
        assert code == "coverage_inactive"
        assert rejected is None

    def test_unknown_model_code_fails_closed_to_safe_fallback(self) -> None:
        state = fresh_state()
        code, rejected = _resolve_escalation_code("totally_made_up_reason", state)
        assert code == "unrecognized_escalation_reason"
        assert rejected == "totally_made_up_reason"

    def test_no_code_at_all_defaults_to_planner_requested_escalation(self) -> None:
        state = fresh_state()
        code, rejected = _resolve_escalation_code(None, state)
        assert code == "planner_requested_escalation"
        assert rejected is None
