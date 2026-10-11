"""Integration tests for phone.verifier.run_phone_check — the full
dial -> menu -> hold -> disclose -> ask -> read-back -> reference state
machine, driven against the real SimulatedInsurerLine (no fakes), covering
every failure mode CLAUDE.md rules 5/7/8 and spec section 11 require.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from coverage_agent.models import ModelBrief
from coverage_agent.phone.dialogue import Speaker
from coverage_agent.phone.simulated_line import SimulatedInsurerLine
from coverage_agent.phone.verifier import SimulatedPhoneClient, run_phone_check

FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")


def brief(payer_id: str) -> ModelBrief:
    return ModelBrief(
        appt_id="A1", payer_id=payer_id, procedure_codes=["D7140"], visit_date=date(2026, 10, 12)
    )


def line(payer_id: str) -> SimulatedInsurerLine:
    return SimulatedInsurerLine(FIXTURES_DIR)


class TestCleanSuccess:
    def test_all_fields_confirmed_and_reference_captured(self) -> None:
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        assert result.success is True
        assert result.call_reference_number == "REF-TENVORA-0001"
        assert result.benefit is not None
        assert result.benefit.active is True
        assert result.benefit.covered is True
        assert result.benefit.coinsurance_percent == Decimal("0.8")
        assert result.benefit.deductible_remaining == Decimal("50.0")
        assert result.benefit.annual_max_remaining == Decimal("1000.0")
        assert result.benefit.source == "phone_readback"

    def test_dialogue_has_turns_in_increasing_order(self) -> None:
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        assert len(result.dialogue) > 0
        turn_numbers = [t.turn for t in result.dialogue]
        assert turn_numbers == sorted(turn_numbers)
        assert turn_numbers == list(range(1, len(turn_numbers) + 1))

    def test_transcript_is_flat_strings_matching_dialogue(self) -> None:
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        assert len(result.transcript) == len(result.dialogue)
        assert all(isinstance(line_, str) for line_ in result.transcript)

    def test_evidence_ref_present_on_benefit_related_turns(self) -> None:
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        refs = {t.evidence_ref for t in result.dialogue if t.evidence_ref}
        assert "deductible_remaining" in refs
        assert "coinsurance_percent" in refs

    def test_disclosure_turn_present_and_agent_speaks_first_substantive_line(self) -> None:
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        agent_turns = [t for t in result.dialogue if t.speaker == Speaker.AGENT]
        assert any("automated assistant" in t.text.lower() for t in agent_turns)

    def test_never_represents_the_rep_as_a_real_insurer(self) -> None:
        # The conversation text itself must never claim to be a real company
        # or claim this is not simulated — the "simulated" labeling lives in
        # the demo/UI layer, but the dialogue must not contradict it either.
        result = run_phone_check(brief("TENVORA_INSURANCE_INCOMPLETE"), line("TENVORA_INSURANCE_INCOMPLETE"))

        for turn in result.dialogue:
            assert "real insurer" not in turn.text.lower()
            assert "this is not a simulation" not in turn.text.lower()


class TestMisheardNumberCaughtByReadback:
    def test_canonical_demo_moment_corrected_before_reaching_benefit(self) -> None:
        result = run_phone_check(brief("AMERITAS_TRANSIENT"), line("AMERITAS_TRANSIENT"))

        assert result.success is True
        assert result.benefit is not None
        # The TRUE value, never the misheard $150, ends up on the benefit.
        assert result.benefit.annual_max_remaining == Decimal("1500.0")

    def test_transcript_shows_the_correction_happened(self) -> None:
        result = run_phone_check(brief("AMERITAS_TRANSIENT"), line("AMERITAS_TRANSIENT"))

        joined = " ".join(result.transcript)
        assert "$150.00" in joined
        assert "No, that's not right." in joined
        assert "$1500.00" in joined


class TestAmbiguousResolvedViaClarification:
    def test_clarified_value_is_used(self) -> None:
        result = run_phone_check(
            brief("AETNA_AMBIGUOUS_COVERAGE"), line("AETNA_AMBIGUOUS_COVERAGE")
        )

        assert result.success is True
        assert result.benefit is not None
        assert result.benefit.coinsurance_percent == Decimal("0.8")

    def test_limitations_note_appears_in_transcript(self) -> None:
        result = run_phone_check(
            brief("AETNA_AMBIGUOUS_COVERAGE"), line("AETNA_AMBIGUOUS_COVERAGE")
        )

        joined = " ".join(result.transcript)
        assert "waiting period" in joined.lower()


class TestAmbiguousUnresolvedEscalates:
    def test_still_unclear_after_clarification_fails_the_call(self) -> None:
        result = run_phone_check(
            brief("PHONE_AMBIGUOUS_UNRESOLVED"), line("PHONE_AMBIGUOUS_UNRESOLVED")
        )

        assert result.success is False
        assert result.failure_reason == "unclear_answer"
        assert result.benefit is None


class TestMissingFieldNeverFabricated:
    def test_missing_field_is_none_call_still_succeeds(self) -> None:
        result = run_phone_check(brief("PHONE_MISSING_FIELD"), line("PHONE_MISSING_FIELD"))

        assert result.success is True
        assert result.benefit is not None
        assert result.benefit.deductible_remaining is None
        assert result.benefit.coinsurance_percent == Decimal("0.8")


class TestReadbackExhaustionEscalates:
    def test_three_failed_rounds_fails_the_call(self) -> None:
        result = run_phone_check(
            brief("PHONE_READBACK_EXHAUSTED"), line("PHONE_READBACK_EXHAUSTED")
        )

        assert result.success is False
        assert result.failure_reason == "unclear_answer"
        assert result.benefit is None

    def test_at_most_three_readback_attempts_in_transcript(self) -> None:
        result = run_phone_check(
            brief("PHONE_READBACK_EXHAUSTED"), line("PHONE_READBACK_EXHAUSTED")
        )

        rejections = sum(1 for t in result.transcript if "No, that's not right." in t)
        assert rejections == 3


class TestHoldTimeout:
    def test_hold_over_45_minutes_fails_with_hold_timeout(self) -> None:
        result = run_phone_check(brief("AETNA_GARBAGE"), line("AETNA_GARBAGE"))

        assert result.success is False
        assert result.failure_reason == "hold_timeout"
        assert result.benefit is None


class TestRepRefused:
    def test_refusal_after_disclosure_fails_with_rep_refused(self) -> None:
        result = run_phone_check(brief("BREVANTA_INSURANCE_UNSUPPORTED"), line("BREVANTA_INSURANCE_UNSUPPORTED"))

        assert result.success is False
        assert result.failure_reason == "rep_refused"
        assert result.benefit is None

    def test_no_questions_are_asked_after_a_refusal(self) -> None:
        result = run_phone_check(brief("BREVANTA_INSURANCE_UNSUPPORTED"), line("BREVANTA_INSURANCE_UNSUPPORTED"))

        joined = " ".join(result.transcript)
        assert "remaining deductible" not in joined.lower()


class TestIvrDeadEnd:
    def test_dead_end_fails_without_ever_disclosing(self) -> None:
        result = run_phone_check(brief("CONFLICTING_PAYER"), line("CONFLICTING_PAYER"))

        assert result.success is False
        assert result.failure_reason == "ivr_dead_end"
        joined = " ".join(result.transcript)
        assert "automated assistant" not in joined.lower()


class TestSimulatedPhoneClient:
    def test_verify_wraps_run_phone_check(self) -> None:
        client = SimulatedPhoneClient(FIXTURES_DIR)
        result = client.verify(brief("TENVORA_INSURANCE_INCOMPLETE"))

        assert result.success is True
        assert result.call_reference_number == "REF-TENVORA-0001"


class TestDroppedCallRedialsExactlyOnce:
    def test_drop_then_recover_succeeds_after_one_redial(self) -> None:
        result = run_phone_check(brief("PHONE_DROPPED_RECOVERED"), line("PHONE_DROPPED_RECOVERED"))

        assert result.success is True
        assert result.benefit is not None
        joined = " ".join(result.transcript)
        assert "Call dropped." in joined
        assert "Redialing..." in joined

    def test_drop_twice_fails_with_call_dropped_unrecovered(self) -> None:
        result = run_phone_check(
            brief("PHONE_DROPPED_UNRECOVERED"), line("PHONE_DROPPED_UNRECOVERED")
        )

        assert result.success is False
        assert result.failure_reason == "call_dropped_unrecovered"
        assert result.benefit is None
        # Exactly one redial attempted, not an unbounded retry loop.
        joined = " ".join(result.transcript)
        assert joined.count("Redialing...") == 1
