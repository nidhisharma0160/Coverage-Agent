"""TDD for followup.py — maps an escalation code to a plain-language message
and a checklist scoped to only what's actually unresolved (spec section 11 /
FR-20). Written before followup.py's implementation.
"""

from __future__ import annotations

import pytest

from coverage_agent.followup import build_checklist

ALL_CODES = [
    "turn_limit_exceeded",
    "planner_error",
    "rejected_member",
    "field_mismatch",
    "coverage_inactive",
    "non_covered",
    "incomplete_benefit_data",
    "hold_timeout",
    "rep_refused",
    "ivr_dead_end",
    "call_dropped_unrecovered",
    "unclear_answer",
    "pm_system_down",
    "some_totally_unknown_code",
]


class TestEveryCodeProducesAUsableEscalation:
    @pytest.mark.parametrize("code", ALL_CODES)
    def test_message_and_checklist_are_non_empty(self, code: str) -> None:
        reason = build_checklist(code, {})

        assert reason.code == code
        assert isinstance(reason.message, str) and reason.message.strip()
        assert isinstance(reason.checklist, list) and len(reason.checklist) > 0


class TestFieldMismatchScopesToDisputedFieldsOnly:
    def test_checklist_mentions_only_disputed_fields(self) -> None:
        reason = build_checklist("field_mismatch", {"disputed_fields": ["annual_max_remaining"]})

        assert reason.disputed_fields == ["annual_max_remaining"]
        joined = " ".join(reason.checklist).lower()
        assert "annual_max_remaining" in joined or "annual maximum" in joined
        # Must not pull in unrelated fields the model/payer agreed on.
        assert "deductible" not in joined
        assert "coinsurance" not in joined

    def test_multiple_disputed_fields_all_named(self) -> None:
        reason = build_checklist(
            "field_mismatch",
            {"disputed_fields": ["active", "coinsurance_percent"]},
        )

        assert set(reason.disputed_fields) == {"active", "coinsurance_percent"}

    def test_missing_disputed_fields_key_is_tolerated(self) -> None:
        reason = build_checklist("field_mismatch", {})

        assert reason.disputed_fields == []
        assert len(reason.checklist) > 0

    def test_non_list_disputed_fields_value_is_tolerated(self) -> None:
        reason = build_checklist("field_mismatch", {"disputed_fields": "not-a-list"})

        assert reason.disputed_fields == []
        assert len(reason.checklist) > 0


class TestIncompleteBenefitDataNamesMissingFields:
    def test_checklist_mentions_missing_fields(self) -> None:
        reason = build_checklist(
            "incomplete_benefit_data", {"missing_fields": ["deductible_remaining"]}
        )

        joined = " ".join(reason.checklist).lower()
        assert "deductible" in joined


class TestRejectedMemberChecklist:
    def test_mentions_member_identity_fields(self) -> None:
        reason = build_checklist("rejected_member", {})

        joined = " ".join(reason.checklist).lower()
        assert "member" in joined
        assert "date of birth" in joined or "dob" in joined


class TestRepRefusedChecklistHasAllFiveQuestions:
    def test_checklist_contains_five_benefit_questions(self) -> None:
        reason = build_checklist("rep_refused", {})

        assert len(reason.checklist) >= 5


class TestHoldTimeoutMessage:
    def test_mentions_call_back_later(self) -> None:
        reason = build_checklist("hold_timeout", {})

        assert "call back" in reason.message.lower()


class TestCoverageInactiveAndNonCoveredSuggestNextSteps:
    def test_inactive_mentions_alternatives(self) -> None:
        reason = build_checklist("coverage_inactive", {})

        joined = reason.message.lower() + " ".join(reason.checklist).lower()
        assert "self-pay" in joined or "new insurance" in joined

    def test_non_covered_mentions_alternatives(self) -> None:
        reason = build_checklist("non_covered", {})

        joined = reason.message.lower() + " ".join(reason.checklist).lower()
        assert "self-pay" in joined or "medical plan" in joined


class TestPmSystemDownMentionsManualEntry:
    def test_message_mentions_enter_manually(self) -> None:
        reason = build_checklist("pm_system_down", {})

        assert "enter manually" in reason.message.lower()


class TestUnknownCodeDoesNotCrash:
    def test_unknown_code_gets_generic_fallback(self) -> None:
        reason = build_checklist("something_nobody_anticipated", {"note": "weird case"})

        assert reason.code == "something_nobody_anticipated"
        assert len(reason.checklist) > 0


class TestRejectedModelCodeIsPreservedButNeverChangesTheMessageItAppearsIn:
    """Phase 5C correction: agent.py passes the model's overridden code
    (and/or its note) through context so the coordinator can see what the
    model actually said, without it ever changing which tailored message/
    checklist was selected.
    """

    def test_rejected_model_code_is_appended_to_a_tailored_message(self) -> None:
        reason = build_checklist(
            "rep_refused", {"rejected_model_code": "unsupported_payer_phone_failed"}
        )

        assert reason.code == "rep_refused"
        assert "unsupported_payer_phone_failed" in reason.message
        # The tailored checklist is untouched by the override.
        assert len(reason.checklist) >= 5

    def test_note_is_appended_to_a_tailored_message(self) -> None:
        reason = build_checklist("hold_timeout", {"note": "rep said call back tomorrow"})

        assert "call back" in reason.message.lower()
        assert "rep said call back tomorrow" in reason.message

    def test_no_note_or_rejected_code_leaves_message_unchanged(self) -> None:
        reason = build_checklist("rep_refused", {})
        assert reason.message == (
            "The representative would not continue with an automated caller. Call manually."
        )

    def test_rejected_model_code_and_note_can_both_be_present(self) -> None:
        reason = build_checklist(
            "rejected_member",
            {"rejected_model_code": "bad_lookup", "note": "double-checked member id"},
        )

        assert "bad_lookup" in reason.message
        assert "double-checked member id" in reason.message
