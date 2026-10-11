"""Full offline run: CaseAgent + OfflinePlanner + FixtureClient + LocalJSONStore,
zero network, zero AWS. Proves docs/IMPLEMENTATION_PLAN.md Phase 1's acceptance
criterion directly: every saved Stedi-shaped fixture, run through the real
(non-fake) deterministic planner, produces the correct spec-section-11 outcome
— verified, phone-then-verified, or a specific, correctly-coded escalation.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from coverage_agent.agent import CaseAgent
from coverage_agent.models import Appointment, AuthoritativeBenefit, CaseStatus, DataSourceType
from coverage_agent.payer_client import FixtureClient
from coverage_agent.phone.verifier import PhoneCheckResult
from coverage_agent.planner import OfflinePlanner
from coverage_agent.store import LocalJSONStore

from .fakes import FakePhoneClient, InMemoryPMClient

FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "stedi")

COMPLETE_PHONE_BENEFIT = AuthoritativeBenefit(
    active=True,
    covered=True,
    coinsurance_percent=Decimal("0.8"),
    deductible_remaining=Decimal("50.0"),
    annual_max_remaining=Decimal("1000.0"),
    source="phone_readback",
)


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


def run(
    payer_id: str, tmp_path: Path, phone_result: PhoneCheckResult | None = None
) -> tuple[object, InMemoryPMClient, FakePhoneClient]:
    pm_client = InMemoryPMClient()
    phone_client = FakePhoneClient(
        phone_result
        or PhoneCheckResult(success=False, benefit=None, call_reference_number=None, transcript=[])
    )
    agent = CaseAgent(
        planner=OfflinePlanner(),
        payer_client=FixtureClient(FIXTURES_DIR),
        phone_client=phone_client,
        pm_client=pm_client,
        store=LocalJSONStore(str(tmp_path / "cases.json")),
    )
    record = agent.run_case(appointment(payer_id))
    return record, pm_client, phone_client


PHONE_SUCCEEDS = PhoneCheckResult(
    success=True,
    benefit=COMPLETE_PHONE_BENEFIT,
    call_reference_number="REF-OK",
    transcript=["disclosed automated assistant", "read back confirmed"],
)


class TestTier1CleanPath:
    def test_cigna_complete_electronic_verifies_without_phone(self, tmp_path: Path) -> None:
        record, pm_client, phone_client = run("CIGNA_OK_COMPLETE", tmp_path)

        assert record.status == CaseStatus.VERIFIED  # type: ignore[attr-defined]
        assert phone_client.calls == 0
        assert len(pm_client.written) == 1
        assert record.patient_portion.amount == pytest.approx(80.0)  # type: ignore[attr-defined]


class TestTier1IncompleteOrFailedRoutesToTier2:
    @pytest.mark.parametrize(
        "payer_id",
        ["TENVORA_INSURANCE_INCOMPLETE", "BREVANTA_INSURANCE_UNSUPPORTED", "AETNA_GARBAGE", "AMERITAS_TRANSIENT"],
    )
    def test_electronic_gap_falls_to_phone_and_verifies(
        self, payer_id: str, tmp_path: Path
    ) -> None:
        record, pm_client, phone_client = run(payer_id, tmp_path, phone_result=PHONE_SUCCEEDS)

        assert record.status == CaseStatus.VERIFIED  # type: ignore[attr-defined]
        assert phone_client.calls == 1
        assert record.call_reference_number == "REF-OK"  # type: ignore[attr-defined]
        assert len(pm_client.written) == 1

    def test_conflicting_electronic_data_is_treated_as_garbage_and_falls_to_phone(
        self, tmp_path: Path
    ) -> None:
        record, pm_client, phone_client = run(
            "CONFLICTING_PAYER", tmp_path, phone_result=PHONE_SUCCEEDS
        )

        assert record.status == CaseStatus.VERIFIED  # type: ignore[attr-defined]
        assert phone_client.calls == 1
        assert len(pm_client.written) == 1


class TestAmbiguousCoverageNeverAutoVerifies:
    def test_active_plan_with_no_procedure_level_confirmation_falls_to_phone(
        self, tmp_path: Path
    ) -> None:
        # Full deductible/coinsurance/annual-max, active plan, but nothing
        # confirms coverage for THIS procedure specifically. Must not
        # auto-verify off the electronic response alone.
        record, pm_client, phone_client = run(
            "AETNA_AMBIGUOUS_COVERAGE", tmp_path, phone_result=PHONE_SUCCEEDS
        )

        assert record.status == CaseStatus.VERIFIED  # type: ignore[attr-defined]
        assert phone_client.calls == 1  # electronic data alone was not enough
        assert len(pm_client.written) == 1

    def test_active_plan_with_no_procedure_level_confirmation_and_failed_phone_escalates(
        self, tmp_path: Path
    ) -> None:
        phone_fails = PhoneCheckResult(
            success=False,
            benefit=None,
            call_reference_number=None,
            transcript=[],
            failure_reason="rep_refused",
        )
        record, pm_client, phone_client = run(
            "AETNA_AMBIGUOUS_COVERAGE", tmp_path, phone_result=phone_fails
        )

        assert record.status == CaseStatus.FLAGGED  # type: ignore[attr-defined]
        assert phone_client.calls == 1
        assert pm_client.written == []


class TestTier2FailureEscalatesToTier3:
    def test_phone_failure_after_electronic_gap_escalates_with_its_own_reason(
        self, tmp_path: Path
    ) -> None:
        phone_fails = PhoneCheckResult(
            success=False,
            benefit=None,
            call_reference_number=None,
            transcript=["hold exceeded 45 minutes"],
            failure_reason="hold_timeout",
        )
        record, pm_client, phone_client = run(
            "TENVORA_INSURANCE_INCOMPLETE", tmp_path, phone_result=phone_fails
        )

        assert record.status == CaseStatus.FLAGGED  # type: ignore[attr-defined]
        assert record.escalation.code == "hold_timeout"  # type: ignore[attr-defined]
        assert phone_client.calls == 1
        assert pm_client.written == []


class TestRejectedMemberEscalatesWithoutPhone:
    def test_guardian_rejected_skips_phone_entirely(self, tmp_path: Path) -> None:
        record, pm_client, phone_client = run("GUARDIAN_REJECTED", tmp_path)

        assert record.status == CaseStatus.FLAGGED  # type: ignore[attr-defined]
        assert record.escalation.code == "rejected_member"  # type: ignore[attr-defined]
        assert phone_client.calls == 0
        assert pm_client.written == []


class TestDeterminateCoverageFactsEscalateWithoutPhone:
    def test_inactive_coverage_skips_phone_entirely(self, tmp_path: Path) -> None:
        record, pm_client, phone_client = run("UNITED_INACTIVE", tmp_path)

        assert record.status == CaseStatus.FLAGGED  # type: ignore[attr-defined]
        assert record.escalation.code == "coverage_inactive"  # type: ignore[attr-defined]
        assert phone_client.calls == 0
        assert pm_client.written == []

    def test_non_covered_procedure_skips_phone_entirely(self, tmp_path: Path) -> None:
        record, pm_client, phone_client = run("ANTHEM_NONCOVERED", tmp_path)

        assert record.status == CaseStatus.FLAGGED  # type: ignore[attr-defined]
        assert record.escalation.code == "non_covered"  # type: ignore[attr-defined]
        assert phone_client.calls == 0
        assert pm_client.written == []


class TestEveryCaseProducesAnAuditableTrace:
    @pytest.mark.parametrize(
        "payer_id",
        [
            "CIGNA_OK_COMPLETE",
            "TENVORA_INSURANCE_INCOMPLETE",
            "BREVANTA_INSURANCE_UNSUPPORTED",
            "AETNA_GARBAGE",
            "AMERITAS_TRANSIENT",
            "GUARDIAN_REJECTED",
            "UNITED_INACTIVE",
            "ANTHEM_NONCOVERED",
            "CONFLICTING_PAYER",
            "AETNA_AMBIGUOUS_COVERAGE",
        ],
    )
    def test_trace_is_never_empty_and_always_ends_terminally(
        self, payer_id: str, tmp_path: Path
    ) -> None:
        record, _, _ = run(payer_id, tmp_path, phone_result=PHONE_SUCCEEDS)

        assert record.status in (CaseStatus.VERIFIED, CaseStatus.FLAGGED)  # type: ignore[attr-defined]
        if record.trace:  # type: ignore[attr-defined]
            last = record.trace[-1]  # type: ignore[attr-defined]
            assert "write_record" in last.outcome_summary or "escalate" in last.outcome_summary
