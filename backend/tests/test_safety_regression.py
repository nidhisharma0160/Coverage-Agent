"""Consolidated safety-regression suite for the Phase 1 correctness review.

Each class below maps directly to one explicit verification point from that
review. These assertions are deliberately redundant with checks already made
elsewhere (test_agent_guards.py, test_agent_integration.py, test_calculator.py,
test_validator.py) — the point of this file is to make each specific safety
property independently auditable in one place, not to introduce new behavior.
"""

from __future__ import annotations

import inspect
from datetime import date
from decimal import Decimal
from pathlib import Path

from coverage_agent.agent import CaseAgent
from coverage_agent.calculator import calculate_dental_patient_portion
from coverage_agent.models import (
    Appointment,
    AuthoritativeBenefit,
    BenefitReading,
    CaseStatus,
    DataSourceType,
    ToolName,
)
from coverage_agent.payer_client import FixtureClient
from coverage_agent.phone.verifier import PhoneCheckResult
from coverage_agent.planner import PlannedToolCall
from coverage_agent.store import LocalJSONStore
from coverage_agent.validator import compare_reading, extract_authoritative

from .fakes import FakePhoneClient, InMemoryPMClient, ScriptedPlanner

FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "stedi")


def appointment(
    payer_id: str,
    procedure_fee: float = 200.0,
    data_source: DataSourceType = DataSourceType.SYNTHETIC_DEMO,
) -> Appointment:
    return Appointment(
        appt_id="A1",
        payer_id=payer_id,
        procedure_codes=["D7140"],
        visit_date=date(2026, 10, 12),
        procedure_fee=procedure_fee,
        patient_name="Synthetic Patient",
        patient_dob=date(1990, 1, 1),
        member_id="SYN-0001",
        data_source=data_source,
    )


class TestModelCannotSubmitOrOverwriteACalculatedDollarAmount:
    def test_calculator_signature_accepts_no_model_supplied_amount(self) -> None:
        params = inspect.signature(calculate_dental_patient_portion).parameters
        assert set(params) == {"benefit", "allowed_amount", "is_synthetic_estimate"}

    def test_write_record_tool_call_with_an_amount_argument_is_refused(
        self, tmp_path: Path
    ) -> None:
        pm_client = InMemoryPMClient()
        agent = CaseAgent(
            planner=ScriptedPlanner(
                [
                    PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                    PlannedToolCall(
                        ToolName.SUBMIT_COVERAGE,
                        {
                            "active": True,
                            "covered": True,
                            "coinsurance_percent": 0.8,
                            "deductible_remaining": 50.0,
                            "annual_max_remaining": 1000.0,
                        },
                    ),
                    PlannedToolCall(ToolName.WRITE_RECORD, {"amount": 999.0}),
                    PlannedToolCall(ToolName.ESCALATE, {}),
                ]
            ),
            payer_client=FixtureClient(FIXTURES_DIR),
            phone_client=FakePhoneClient(
                PhoneCheckResult(
                    success=False, benefit=None, call_reference_number=None, transcript=[]
                )
            ),
            pm_client=pm_client,
            store=LocalJSONStore(str(tmp_path / "cases.json")),
        )

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert pm_client.written == []
        assert record.status == CaseStatus.FLAGGED

    def test_benefit_reading_model_has_no_amount_field(self) -> None:
        assert "amount" not in BenefitReading.model_fields
        assert "patient_portion" not in BenefitReading.model_fields


class TestPayerModelDisagreementLocksTheCase:
    def test_mismatched_submit_coverage_locks_and_blocks_write(self, tmp_path: Path) -> None:
        pm_client = InMemoryPMClient()
        agent = CaseAgent(
            planner=ScriptedPlanner(
                [
                    PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                    PlannedToolCall(
                        ToolName.SUBMIT_COVERAGE,
                        {
                            "active": True,
                            "covered": True,
                            "coinsurance_percent": 0.8,
                            "deductible_remaining": 50.0,
                            "annual_max_remaining": 1500.0,  # payer says 1000.0
                        },
                    ),
                    PlannedToolCall(ToolName.WRITE_RECORD, {}),
                    PlannedToolCall(ToolName.ESCALATE, {}),
                ]
            ),
            payer_client=FixtureClient(FIXTURES_DIR),
            phone_client=FakePhoneClient(
                PhoneCheckResult(
                    success=False, benefit=None, call_reference_number=None, transcript=[]
                )
            ),
            pm_client=pm_client,
            store=LocalJSONStore(str(tmp_path / "cases.json")),
        )

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "field_mismatch"
        assert pm_client.written == []
        assert record.patient_portion is None


class TestUnknownValuesNeverSilentlyBecomeZeroOrFalse:
    def test_empty_payer_response_leaves_every_field_none_not_zero_or_false(self) -> None:
        benefit = extract_authoritative({"benefitsInformation": []}, ["D7140"])

        assert benefit.active is None
        assert benefit.covered is None
        assert benefit.coinsurance_percent is None
        assert benefit.deductible_remaining is None
        assert benefit.annual_max_remaining is None
        # Explicitly not the falsy/zero defaults a careless implementation
        # might substitute:
        assert benefit.active is not False
        assert benefit.covered is not False
        assert benefit.coinsurance_percent != Decimal("0")

    def test_absence_of_exclusion_code_does_not_imply_covered_true(self) -> None:
        # The exact bug this review was triggered by.
        benefit = extract_authoritative(
            {"benefitsInformation": [{"code": "1"}]}, ["D7140"]
        )

        assert benefit.covered is None
        assert benefit.covered is not True

    def test_model_claiming_a_known_false_as_true_is_a_mismatch_not_accepted(self) -> None:
        authoritative = AuthoritativeBenefit(active=False, covered=None, source="stedi_271")
        reading = BenefitReading(active=True, covered=None)

        result = compare_reading(reading, authoritative)

        assert result.accepted is False

    def test_model_claiming_unknown_covered_as_false_is_a_mismatch_not_accepted(self) -> None:
        authoritative = AuthoritativeBenefit(active=True, covered=None, source="stedi_271")
        reading = BenefitReading(active=True, covered=False)

        result = compare_reading(reading, authoritative)

        assert result.accepted is False


def make_agent(
    planner: object, pm_client: InMemoryPMClient, tmp_path: Path, phone_result: PhoneCheckResult
) -> CaseAgent:
    return CaseAgent(
        planner=planner,  # type: ignore[arg-type]
        payer_client=FixtureClient(FIXTURES_DIR),
        phone_client=FakePhoneClient(phone_result),
        pm_client=pm_client,
        store=LocalJSONStore(str(tmp_path / "cases.json")),
    )


MATCHING_SUBMIT_ARGS = {
    "active": True,
    "covered": True,
    "coinsurance_percent": 0.8,
    "deductible_remaining": 50.0,
    "annual_max_remaining": 1000.0,
}


class TestSyntheticEstimateSafetyGate:
    """The final Phase 1 safety gate: synthetic_allowed_amount() may only be
    used for an Appointment explicitly marked data_source=SYNTHETIC_DEMO.
    Classification lives on the immutable Appointment, set once at intake —
    never on CaseState, never derived from a tool argument, so the model has
    no path to influence it.
    """

    def test_synthetic_demo_case_can_use_the_simplified_calculation(
        self, tmp_path: Path
    ) -> None:
        pm_client = InMemoryPMClient()
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.SUBMIT_COVERAGE, dict(MATCHING_SUBMIT_ARGS)),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        agent = make_agent(
            planner,
            pm_client,
            tmp_path,
            PhoneCheckResult(
                success=False, benefit=None, call_reference_number=None, transcript=[]
            ),
        )

        record = agent.run_case(
            appointment("CIGNA_OK_COMPLETE", data_source=DataSourceType.SYNTHETIC_DEMO)
        )

        assert record.status == CaseStatus.VERIFIED
        assert record.data_source == DataSourceType.SYNTHETIC_DEMO
        assert record.patient_portion is not None
        assert record.patient_portion.is_synthetic_estimate is True
        assert len(pm_client.written) == 1

    def test_real_source_case_without_verified_amount_cannot_write_an_estimate(
        self, tmp_path: Path
    ) -> None:
        # Electronic data alone is incomplete for CIGNA_OK_COMPLETE-shaped
        # payers in general, but here we force the real-source path through
        # phone to isolate exactly one variable: no verified_allowed_amount.
        unverified_benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            verified_allowed_amount=None,
            source="phone_readback",
        )
        pm_client = InMemoryPMClient()
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.SUBMIT_COVERAGE, dict(MATCHING_SUBMIT_ARGS)),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
                PlannedToolCall(
                    ToolName.ESCALATE, {"code": "missing_verified_allowed_amount"}
                ),
            ]
        )
        agent = make_agent(
            planner,
            pm_client,
            tmp_path,
            PhoneCheckResult(
                success=True,
                benefit=unverified_benefit,
                call_reference_number="REF-REAL-1",
                transcript=[],
            ),
        )

        record = agent.run_case(
            appointment("DELTA_UNSUPPORTED", data_source=DataSourceType.REAL_SOURCE)
        )

        assert record.status == CaseStatus.FLAGGED
        assert record.patient_portion is None
        assert pm_client.written == []
        assert any(
            "missing_verified_allowed_amount" in t.outcome_summary for t in record.trace
        )
        assert record.escalation is not None
        assert record.escalation.code == "missing_verified_allowed_amount"

    def test_real_source_case_with_verified_amount_can_write_an_estimate(
        self, tmp_path: Path
    ) -> None:
        # Proves the gate is a real conditional (escalates only when the
        # verified amount is genuinely absent), not an unconditional block on
        # every REAL_SOURCE case.
        verified_benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            verified_allowed_amount=Decimal("180.00"),
            source="phone_readback",
        )
        pm_client = InMemoryPMClient()
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.SUBMIT_COVERAGE, dict(MATCHING_SUBMIT_ARGS)),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        agent = make_agent(
            planner,
            pm_client,
            tmp_path,
            PhoneCheckResult(
                success=True,
                benefit=verified_benefit,
                call_reference_number="REF-REAL-2",
                transcript=[],
            ),
        )

        # billed fee is 200.0, deliberately different from the verified
        # allowed amount of 180.0, so a passing test proves the verified
        # amount was used and the billed fee was not substituted.
        record = agent.run_case(
            appointment(
                "DELTA_UNSUPPORTED", procedure_fee=200.0, data_source=DataSourceType.REAL_SOURCE
            )
        )

        assert record.status == CaseStatus.VERIFIED
        assert record.patient_portion is not None
        assert record.patient_portion.is_synthetic_estimate is False
        # deductible 50 -> remainder 130 -> plan 104, patient 26 -> total 76.00
        assert record.patient_portion.amount == Decimal("76.00")
        assert len(pm_client.written) == 1

    def test_model_cannot_flip_real_source_case_to_synthetic_via_tool_arguments(
        self, tmp_path: Path
    ) -> None:
        unverified_benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            verified_allowed_amount=None,
            source="phone_readback",
        )
        pm_client = InMemoryPMClient()
        # The planner smuggles a "data_source" key into every tool call it
        # controls arguments for. None of these have a field to land in:
        # BenefitReading has no data_source field (pydantic ignores unknown
        # kwargs by default), and write_record/escalate don't read one either.
        smuggled = {"data_source": "synthetic_demo"}
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE, {**MATCHING_SUBMIT_ARGS, **smuggled}
                ),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
                PlannedToolCall(ToolName.ESCALATE, dict(smuggled)),
            ]
        )
        agent = make_agent(
            planner,
            pm_client,
            tmp_path,
            PhoneCheckResult(
                success=True,
                benefit=unverified_benefit,
                call_reference_number="REF-REAL-3",
                transcript=[],
            ),
        )

        record = agent.run_case(
            appointment("DELTA_UNSUPPORTED", data_source=DataSourceType.REAL_SOURCE)
        )

        # Still gated as REAL_SOURCE and still blocked — the smuggled key had
        # zero effect on classification or on the write-back gate.
        assert record.data_source == DataSourceType.REAL_SOURCE
        assert record.status == CaseStatus.FLAGGED
        assert record.patient_portion is None
        assert pm_client.written == []


class TestUnexpectedToolArgumentsAreRejectedNotSilentlyAccepted:
    """Phase 2 tightening: BenefitReading now forbids unknown keys outright
    (model_config extra="forbid"), so a model trying to smuggle anything
    beyond the seven known benefit fields through submit_coverage fails
    loudly instead of being silently dropped.
    """

    def test_benefit_reading_rejects_an_unexpected_key(self) -> None:
        import pytest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            BenefitReading(active=True, amount=999.0)  # type: ignore[call-arg]

    def test_benefit_reading_rejects_a_smuggled_data_source_key(self) -> None:
        import pytest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            BenefitReading(active=True, data_source="synthetic_demo")  # type: ignore[call-arg]

    def test_full_benefit_dump_minus_source_and_verified_amount_is_accepted(self) -> None:
        # Guards against reintroducing the exact leak this tightening caught:
        # AuthoritativeBenefit.model_dump(exclude={"source"}) alone used to
        # leak verified_allowed_amount into what OfflinePlanner echoes back
        # as submit_coverage arguments, which extra="forbid" then rejected
        # even for the well-behaved planner. The dump agent.py actually uses
        # (excluding verified_allowed_amount too) must remain accepted.
        benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            verified_allowed_amount=Decimal("180.0"),
            source="phone_readback",
        )
        dumped = benefit.model_dump(exclude={"source", "verified_allowed_amount"})
        BenefitReading(**dumped)  # must not raise


class TestNoRealPatientDataIsUsed:
    def test_synthetic_appointment_uses_placeholder_identity_fields(self) -> None:
        appt = appointment("CIGNA_OK_COMPLETE")

        assert appt.patient_name == "Synthetic Patient"
        assert appt.member_id.startswith("SYN-")
        assert appt.patient_dob == date(1990, 1, 1)
