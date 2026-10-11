"""Tests for phone.simulated_line — the scripted conversation engine's
loader and per-primitive mechanics, independent of verifier.py's
orchestration (covered separately in test_phone_verifier.py).
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from coverage_agent.phone.simulated_line import (
    CallDroppedError,
    SimulatedInsurerLine,
    format_spoken_value,
    load_call_script,
)

FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")


class TestLoadCallScript:
    def test_loads_ok_script_with_all_fields(self) -> None:
        script = load_call_script(FIXTURES_DIR, "TENVORA_INSURANCE_INCOMPLETE")

        assert script.disposition == "ok"
        assert script.call_reference_number == "REF-TENVORA-0001"
        assert script.fields["active"].value is True
        assert script.fields["coinsurance_percent"].value == Decimal("0.8")

    def test_missing_fixture_raises_file_not_found(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_call_script(FIXTURES_DIR, "NO_SUCH_PAYER")

    def test_misheard_value_is_parsed(self) -> None:
        script = load_call_script(FIXTURES_DIR, "AMERITAS_TRANSIENT")

        field = script.fields["annual_max_remaining"]
        assert field.value == Decimal("1500.0")
        assert field.misheard_value == Decimal("150.0")

    def test_missing_field_flag_is_parsed(self) -> None:
        script = load_call_script(FIXTURES_DIR, "PHONE_MISSING_FIELD")

        assert script.fields["deductible_remaining"].missing is True
        assert script.fields["deductible_remaining"].value is None

    def test_ambiguous_and_unresolvable_flags_parsed(self) -> None:
        script = load_call_script(FIXTURES_DIR, "PHONE_AMBIGUOUS_UNRESOLVED")

        field = script.fields["coinsurance_percent"]
        assert field.ambiguous is True
        assert field.unresolvable is True

    def test_drop_at_field_parsed(self) -> None:
        script = load_call_script(FIXTURES_DIR, "PHONE_DROPPED_RECOVERED")

        assert script.drop_at_field == "annual_max_remaining"
        assert script.disposition == "dropped_then_recovered"

    def test_unknown_disposition_rejected(self, tmp_path: Path) -> None:
        bad = tmp_path / "BAD_PAYER.json"
        bad.write_text('{"disposition": "not_a_real_disposition", "fields": {}}')

        with pytest.raises(ValueError, match="Unknown call script disposition"):
            load_call_script(str(tmp_path), "BAD_PAYER")


class TestFormatSpokenValue:
    def test_boolean_fields(self) -> None:
        assert format_spoken_value("active", True) == "yes"
        assert format_spoken_value("covered", False) == "no"

    def test_percent_field(self) -> None:
        assert format_spoken_value("coinsurance_percent", Decimal("0.8")) == "80 percent"

    def test_dollar_field(self) -> None:
        assert format_spoken_value("deductible_remaining", Decimal("50")) == "$50.00"


class TestSimulatedInsurerLineBasicMechanics:
    def test_navigate_menu_true_for_ok_disposition(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.navigate_menu() is True

    def test_navigate_menu_false_for_ivr_dead_end(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("CONFLICTING_PAYER")
        assert line.navigate_menu() is False

    def test_disclose_true_for_ok_disposition(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.disclose_automated_assistant() is True

    def test_disclose_false_for_rep_refused(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("BREVANTA_INSURANCE_UNSUPPORTED")
        assert line.disclose_automated_assistant() is False

    def test_wait_on_hold_returns_scripted_minutes(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("AETNA_GARBAGE")
        assert line.wait_on_hold() == 50

    def test_get_call_reference_number(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.get_call_reference_number() == "REF-TENVORA-0001"

    def test_using_line_before_dial_raises(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        with pytest.raises(RuntimeError):
            line.navigate_menu()


class TestAskQuestionAnswerShapes:
    def test_confirmed_answer_text(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        text = line.ask_question("active", "Is the plan active?")
        assert "active" in text.lower()

    def test_missing_field_answer_text(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_MISSING_FIELD")
        text = line.ask_question("deductible_remaining", "What is the deductible?")
        assert "don't have that information" in text.lower()

    def test_first_ask_of_misheard_field_returns_wrong_value(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("AMERITAS_TRANSIENT")
        text = line.ask_question("annual_max_remaining", "What is the annual max?")
        assert "$150.00" in text

    def test_ambiguous_field_first_ask_is_hedging(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("AETNA_AMBIGUOUS_COVERAGE")
        text = line.ask_question("coinsurance_percent", "What percent?")
        assert "not entirely sure" in text.lower()

    def test_ambiguous_field_second_ask_resolves(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("AETNA_AMBIGUOUS_COVERAGE")
        line.ask_question("coinsurance_percent", "What percent?")
        text = line.ask_question("coinsurance_percent", "Could you clarify?")
        assert "80%" in text

    def test_unresolvable_ambiguous_field_stays_hedging_on_second_ask(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_AMBIGUOUS_UNRESOLVED")
        line.ask_question("coinsurance_percent", "What percent?")
        text = line.ask_question("coinsurance_percent", "Could you clarify?")
        assert "still not completely certain" in text.lower()


class TestReadBack:
    def test_confirms_the_true_value(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.read_back("deductible_remaining", "$50.00") is True

    def test_rejects_a_wrong_value(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.read_back("deductible_remaining", "$99.00") is False

    def test_readback_on_a_field_with_no_script_entry_is_rejected(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("TENVORA_INSURANCE_INCOMPLETE")
        assert line.read_back("not_a_real_field", "yes") is False

    def test_readback_on_a_missing_value_field_is_rejected(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_MISSING_FIELD")
        assert line.read_back("deductible_remaining", "$0.00") is False

    def test_always_reject_readback_field_never_confirms_even_the_true_value(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_READBACK_EXHAUSTED")
        assert line.read_back("annual_max_remaining", "$1000.00") is False

    def test_misheard_field_confirms_after_restating_true_value(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("AMERITAS_TRANSIENT")
        line.ask_question("annual_max_remaining", "What is the annual max?")
        # agent reads back the misheard value -> rejected
        assert line.read_back("annual_max_remaining", "$150.00") is False
        # agent re-asks, now gets the true value
        corrected_text = line.ask_question("annual_max_remaining", "Could you restate it?")
        assert "$1500.00" in corrected_text
        # reads back the corrected value -> confirmed
        assert line.read_back("annual_max_remaining", "$1500.00") is True


class TestCallDrop:
    def test_drops_on_first_attempt_for_dropped_then_recovered(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_DROPPED_RECOVERED")
        with pytest.raises(CallDroppedError):
            line.ask_question("annual_max_remaining", "What is the annual max?")

    def test_does_not_drop_on_second_attempt_for_dropped_then_recovered(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_DROPPED_RECOVERED")
        with pytest.raises(CallDroppedError):
            line.ask_question("annual_max_remaining", "What is the annual max?")
        line.dial("PHONE_DROPPED_RECOVERED")  # redial, attempt 2
        text = line.ask_question("annual_max_remaining", "What is the annual max?")
        assert "$1000.00" in text

    def test_drops_again_on_second_attempt_for_dropped_unrecovered(self) -> None:
        line = SimulatedInsurerLine(FIXTURES_DIR)
        line.dial("PHONE_DROPPED_UNRECOVERED")
        with pytest.raises(CallDroppedError):
            line.ask_question("annual_max_remaining", "What is the annual max?")
        line.dial("PHONE_DROPPED_UNRECOVERED")
        with pytest.raises(CallDroppedError):
            line.ask_question("annual_max_remaining", "What is the annual max?")
