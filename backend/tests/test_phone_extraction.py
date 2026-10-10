"""TDD for phone.extraction — turning a (scripted, synthetic) representative
response into a typed value for the read-back loop. Written before the
implementation.

The simulated line's response text is entirely under our own control, so
this parser can rely on deterministic marker phrases rather than real NLU —
but it must still never guess: anything it doesn't recognize must come back
as MISSING, never a fabricated value (CLAUDE.md rule 9).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from coverage_agent.phone.extraction import (
    FIELD_QUESTIONS,
    AnswerStatus,
    extract_benefit_value,
)


class TestFieldQuestionsCanonicalSet:
    def test_exactly_the_five_benefit_fields(self) -> None:
        assert set(FIELD_QUESTIONS) == {
            "active",
            "covered",
            "coinsurance_percent",
            "deductible_remaining",
            "annual_max_remaining",
        }

    def test_every_question_is_a_non_empty_string(self) -> None:
        for question in FIELD_QUESTIONS.values():
            assert isinstance(question, str) and question.strip()


class TestConfirmedPercent:
    def test_whole_percent(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["coinsurance_percent"], "The plan pays 80% for this procedure."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value == Decimal("0.8")

    def test_zero_percent(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["coinsurance_percent"], "The plan pays 0% for this procedure."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value == Decimal("0")


class TestConfirmedDollar:
    def test_simple_amount(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["deductible_remaining"], "The remaining deductible is $50.00."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value == Decimal("50.00")

    def test_amount_with_thousands_comma(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["annual_max_remaining"],
            "The remaining annual maximum is $1,500.00.",
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value == Decimal("1500.00")

    def test_zero_amount(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["deductible_remaining"], "The remaining deductible is $0.00."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value == Decimal("0.00")


class TestConfirmedBoolean:
    def test_active_yes(self) -> None:
        result = extract_benefit_value(FIELD_QUESTIONS["active"], "Yes, the plan is active.")
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value is True

    def test_active_no(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["active"], "No, the plan is not active."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value is False

    def test_covered_yes(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["covered"], "Yes, the procedure is covered."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value is True

    def test_covered_no(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["covered"], "No, that procedure is not covered."
        )
        assert result.status == AnswerStatus.CONFIRMED
        assert result.value is False

    def test_inactive_does_not_falsely_match_as_active(self) -> None:
        # "inactive" contains "active" as a substring — must not be read as True.
        result = extract_benefit_value(
            FIELD_QUESTIONS["active"], "The plan is currently inactive."
        )
        assert result.value is False


class TestMissing:
    def test_explicit_no_information(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["deductible_remaining"],
            "I don't have that information available in our system.",
        )
        assert result.status == AnswerStatus.MISSING
        assert result.value is None

    def test_unrecognized_text_falls_back_to_missing_never_guesses(self) -> None:
        result = extract_benefit_value(FIELD_QUESTIONS["active"], "Please hold the line.")
        assert result.status == AnswerStatus.MISSING
        assert result.value is None


class TestAmbiguous:
    def test_hedging_response(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["coinsurance_percent"],
            "I'm not entirely sure, let me check... it might be around 80 percent.",
        )
        assert result.status == AnswerStatus.AMBIGUOUS
        assert result.value is None

    def test_still_uncertain_after_clarification(self) -> None:
        result = extract_benefit_value(
            FIELD_QUESTIONS["annual_max_remaining"],
            "I'm still not completely certain, I'm sorry.",
        )
        assert result.status == AnswerStatus.AMBIGUOUS
        assert result.value is None


class TestNeverFabricatesAValue:
    @pytest.mark.parametrize(
        "text",
        [
            "",
            "Thank you for calling.",
            "One moment please.",
        ],
    )
    def test_empty_or_irrelevant_text_never_produces_a_value(self, text: str) -> None:
        result = extract_benefit_value(FIELD_QUESTIONS["deductible_remaining"], text)
        assert result.value is None
        assert result.status in (AnswerStatus.MISSING, AnswerStatus.AMBIGUOUS)
