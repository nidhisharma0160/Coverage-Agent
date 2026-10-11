"""TDD for agent.CaseAgent — the full per-case loop, exercised end to end
against misbehaving fake planners (CLAUDE.md: guard tests must use a
misbehaving fake planner, not just OfflinePlanner). Written before agent.py's
implementation.

Uses FixtureClient against the saved Stedi-shaped fixtures from
fixtures/stedi/, FakePhoneClient/InMemoryPMClient from tests/fakes.py, and
LocalJSONStore against a tmp_path — zero network, zero AWS.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from coverage_agent.agent import MAX_TURNS, CaseAgent
from coverage_agent.models import (
    Appointment,
    AuthoritativeBenefit,
    CaseStatus,
    DataSourceType,
    PlanType,
    ToolName,
)
from coverage_agent.payer_client import FixtureClient, HttpResponse, StediEligibilityClient
from coverage_agent.phone.verifier import PhoneCheckResult, SimulatedPhoneClient
from coverage_agent.planner import PlannedToolCall
from coverage_agent.store import LocalJSONStore

from .fakes import (
    AlwaysFailingPMClient,
    CallableScriptedPlanner,
    FakePhoneClient,
    InMemoryPMClient,
    RaisingPlanner,
    ScriptedPlanner,
)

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


def make_agent(
    planner: object, store_path: Path, phone_result: PhoneCheckResult | None = None
) -> tuple[CaseAgent, InMemoryPMClient, FakePhoneClient]:
    pm_client = InMemoryPMClient()
    phone_client = FakePhoneClient(
        phone_result
        or PhoneCheckResult(success=False, benefit=None, call_reference_number=None, transcript=[])
    )
    agent = CaseAgent(
        planner=planner,  # type: ignore[arg-type]
        payer_client=FixtureClient(FIXTURES_DIR),
        phone_client=phone_client,
        pm_client=pm_client,
        store=LocalJSONStore(str(store_path / "cases.json")),
    )
    return agent, pm_client, phone_client


class TestGuardRejectsWriteRecordWithoutMatchingSubmitCoverage:
    def test_write_record_first_is_refused_and_never_written(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.WRITE_RECORD, {})])
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []
        assert all(
            "guard_rejected" in t.outcome_summary
            or "write_without_validated_coverage" in t.outcome_summary
            for t in record.trace
        )


class TestGuardRejectsPhoneBeforeEligibility:
    def test_phone_first_is_refused_and_never_dialed(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.PHONE_INSURER, {})])
        agent, _, phone_client = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert phone_client.calls == 0


class TestGuardBlocksPhoneAfterRejectedLookup:
    def test_phone_after_rejected_is_refused_and_never_dialed(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
            ]
        )
        agent, _, phone_client = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("GUARDIAN_REJECTED"))

        assert record.status == CaseStatus.FLAGGED
        assert phone_client.calls == 0


class TestGuardAllowsAtMostOnePhoneAttempt:
    def test_second_phone_attempt_is_refused(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
            ]
        )
        agent, _, phone_client = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("TENVORA_INSURANCE_INCOMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert phone_client.calls == 1


class TestModelPayerDisagreementLocksCaseAndEscalates:
    def test_wrong_reading_locks_case_no_write_disputed_field_named(self, tmp_path: Path) -> None:
        # The canonical demo moment: model reads $1,500, payer says $400 (here
        # analogous: payer annual_max_remaining=1000, model claims 1500).
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE,
                    {
                        "active": True,
                        "covered": True,
                        "coinsurance_percent": 0.8,
                        "deductible_remaining": 50.0,
                        "annual_max_remaining": 1500.0,  # wrong: payer says 1000.0
                    },
                ),
                PlannedToolCall(ToolName.ESCALATE, {}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "field_mismatch"
        assert record.escalation.disputed_fields == ["annual_max_remaining"]
        assert pm_client.written == []
        assert record.pm_write_back_completed is False
        assert record.patient_portion is None
        assert record.verified_benefit is None
        # Structured payer-vs-model values (Phase 5B.1) — a dashboard must
        # be able to read these directly, not parse trace[].outcome_summary.
        assert len(record.escalation.mismatches) == 1
        mismatch = record.escalation.mismatches[0]
        assert mismatch.field == "annual_max_remaining"
        assert mismatch.payer_value == Decimal("1000.0")
        assert mismatch.model_value == Decimal("1500.0")

    def test_write_record_attempt_after_lock_is_also_refused(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE,
                    {
                        "active": True,
                        "covered": True,
                        "coinsurance_percent": 0.8,
                        "deductible_remaining": 50.0,
                        "annual_max_remaining": 1500.0,
                    },
                ),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
                PlannedToolCall(ToolName.ESCALATE, {}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []


class TestHappyPathWritesVerifiedRecord:
    def test_matching_reading_produces_verified_record(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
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
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE", procedure_fee=200.0))

        assert record.status == CaseStatus.VERIFIED
        assert record.plan_type == PlanType.DENTAL
        assert record.patient_portion is not None
        assert record.patient_portion.amount == pytest.approx(80.0)
        assert len(pm_client.written) == 1
        assert pm_client.written[0].appt_id == "A1"
        assert record.payer_id == "CIGNA_OK_COMPLETE"
        assert record.procedure_codes == ["D7140"]
        assert record.updated_at is not None
        assert record.verified_benefit is not None
        assert record.verified_benefit.active is True
        assert record.verified_benefit.covered is True
        assert record.verified_benefit.annual_max_remaining == pytest.approx(1000.0)
        assert record.pm_write_back_completed is True
        assert record.planner_source == "offline_scripted"
        assert record.patient_portion.allowed_amount == Decimal("200.00")
        assert record.patient_portion.deductible_applied == Decimal("50.00")
        assert record.patient_portion.patient_coinsurance_share == Decimal("30.00")

    def test_flagged_record_never_carries_a_verified_benefit(self, tmp_path: Path) -> None:
        """'Never display a fabricated verified outcome': a case that
        escalates must not carry verified_benefit, even though
        state.authoritative may have been populated along the way.
        """
        planner = ScriptedPlanner([PlannedToolCall(ToolName.ESCALATE, {"code": "no_api"})])
        agent, _, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.verified_benefit is None


class TestCaseRecordCarriesPayerProcedureAndTimestampForDashboard:
    """Phase 5B: the dashboard's case list needs payer/procedure/last-
    updated without re-deriving them from the original Appointment —
    confirms both the VERIFIED and FLAGGED paths set all three.
    """

    def test_flagged_record_also_carries_payer_procedure_and_timestamp(
        self, tmp_path: Path
    ) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.ESCALATE, {"code": "no_api"})])
        agent, _, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.payer_id == "CIGNA_OK_COMPLETE"
        assert record.procedure_codes == ["D7140"]
        assert record.updated_at is not None


class TestPlannerRaisesExceptionEscalatesImmediately:
    def test_planner_crash_escalates_without_looping(self, tmp_path: Path) -> None:
        agent, pm_client, _ = make_agent(RaisingPlanner(), tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "planner_error"
        assert len(record.trace) == 0
        assert pm_client.written == []


class TestUnexpectedToolExecutionErrorEscalatesWithoutCrashing:
    def test_pm_system_failure_is_caught_not_raised(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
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
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        pm_client = AlwaysFailingPMClient()
        from coverage_agent.agent import CaseAgent as _CaseAgent

        agent = _CaseAgent(
            planner=planner,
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
        assert record.escalation.code == "agent_error"


class TestUnknownToolFromPlannerIsGuardRejected:
    def test_unknown_tool_does_not_crash_and_eventually_escalates(self, tmp_path: Path) -> None:
        planner = CallableScriptedPlanner(lambda ctx: PlannedToolCall("not_a_real_tool", {}))
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []


class TestMalformedSubmitCoverageArgumentsRejected:
    def test_unparseable_argument_value_is_guard_rejected(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.SUBMIT_COVERAGE, {"coinsurance_percent": "not-a-number"}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []


class TestWriteRecordWithSmugggledAmountIsRejected:
    def test_amount_argument_on_write_record_is_refused(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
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
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []


class TestCoverageInactiveWriteAttemptIsSafelyRefused:
    def test_write_record_is_blocked_before_submit_coverage_when_reading_disagrees(
        self, tmp_path: Path
    ) -> None:
        # UNITED_INACTIVE's authoritative covered is None (no procedure-level
        # evidence either way); claiming covered=True here is itself a
        # mismatch, so the case locks at submit_coverage and never reaches
        # write_record at all.
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE,
                    {"active": False, "covered": True},
                ),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
                PlannedToolCall(ToolName.ESCALATE, {}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("UNITED_INACTIVE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []

    def test_write_record_reaching_calculator_on_inactive_coverage_is_refused(
        self, tmp_path: Path
    ) -> None:
        # A reading that accurately matches the (inactive, coverage-unknown)
        # authoritative data is accepted by submit_coverage, so this exercises
        # calculator.CoverageInactiveError via write_record's guard, not a
        # submit_coverage lock.
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE,
                    {"active": False, "covered": None},
                ),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
                PlannedToolCall(ToolName.ESCALATE, {}),
            ]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("UNITED_INACTIVE"))

        assert record.status == CaseStatus.FLAGGED
        assert pm_client.written == []


class TestConflictingPayerResponseRoutesToPhone:
    def test_conflicting_electronic_data_is_treated_as_garbage_then_phone_succeeds(
        self, tmp_path: Path
    ) -> None:
        phone_benefit = AuthoritativeBenefit(
            active=True,
            covered=True,
            coinsurance_percent=Decimal("0.8"),
            deductible_remaining=Decimal("50.0"),
            annual_max_remaining=Decimal("1000.0"),
            source="phone_readback",
        )
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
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
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        phone_result = PhoneCheckResult(
            success=True,
            benefit=phone_benefit,
            call_reference_number="REF-123",
            transcript=["disclosed automated assistant", "read back confirmed"],
        )
        agent, pm_client, phone_client = make_agent(planner, tmp_path, phone_result=phone_result)

        record = agent.run_case(appointment("CONFLICTING_PAYER", procedure_fee=200.0))

        assert record.status == CaseStatus.VERIFIED
        assert record.call_reference_number == "REF-123"
        assert phone_client.calls == 1
        assert len(pm_client.written) == 1
        assert any("garbage" in t.outcome_summary for t in record.trace)


class TestTurnLimitExceeded:
    def test_planner_that_only_ever_rechecks_eligibility_escalates_at_turn_limit(
        self, tmp_path: Path
    ) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {})])
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "turn_limit_exceeded"
        assert len(record.trace) == MAX_TURNS
        assert pm_client.written == []


class TestModelBriefNeverContainsPhi:
    def test_brief_passed_to_planner_excludes_identifiers(self, tmp_path: Path) -> None:
        captured_briefs = []

        def capture(ctx: object) -> PlannedToolCall:
            captured_briefs.append(ctx.brief)  # type: ignore[attr-defined]
            return PlannedToolCall(ToolName.ESCALATE, {})

        agent, _, _ = make_agent(CallableScriptedPlanner(capture), tmp_path)
        appt = appointment("CIGNA_OK_COMPLETE")
        agent.run_case(appt)

        assert len(captured_briefs) >= 1
        for brief in captured_briefs:
            dumped = brief.model_dump()
            assert "patient_name" not in dumped
            assert "patient_dob" not in dumped
            assert "member_id" not in dumped

    def test_history_fed_back_to_planner_contains_no_identifiers(self, tmp_path: Path) -> None:
        captured_histories = []

        def capture(ctx: object) -> PlannedToolCall:
            captured_histories.append(list(ctx.history))  # type: ignore[attr-defined]
            if len(captured_histories) == 1:
                return PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {})
            return PlannedToolCall(ToolName.ESCALATE, {})

        agent, _, _ = make_agent(CallableScriptedPlanner(capture), tmp_path)
        appt = appointment("CIGNA_OK_COMPLETE")
        agent.run_case(appt)

        serialized = str(captured_histories)
        assert appt.patient_name not in serialized
        assert appt.member_id not in serialized
        assert str(appt.patient_dob) not in serialized


class TestEscalationCodeContractPreservesAuthoritativeFailure:
    """Phase 5C correction: a live Bedrock model invented its own escalate
    code ("unsupported_payer_phone_failed") instead of echoing the
    simulated insurer's actual failure_reason ("rep_refused"), so the
    coordinator saw a generic checklist instead of the tailored
    rep_refused one. A model-generated code must never override an
    authoritative upstream failure reason (CLAUDE.md rule 9).
    """

    def test_invented_model_code_is_overridden_by_rep_refused_with_tailored_checklist(
        self, tmp_path: Path
    ) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.ESCALATE, {"code": "unsupported_payer_phone_failed"}),
            ]
        )
        agent, pm_client, _ = make_agent(
            planner,
            tmp_path,
            PhoneCheckResult(
                success=False,
                benefit=None,
                call_reference_number=None,
                transcript=[],
                failure_reason="rep_refused",
            ),
        )

        record = agent.run_case(appointment("BREVANTA_INSURANCE_UNSUPPORTED"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "rep_refused"
        # The tailored rep_refused checklist (the five benefit questions),
        # not the generic one-line "review manually" fallback.
        assert len(record.escalation.checklist) >= 5
        assert pm_client.written == []
        assert record.patient_portion is None
        # Stored audit trace reflects the authoritative classification.
        assert any(
            t.tool == ToolName.ESCALATE and "rep_refused" in t.outcome_summary for t in record.trace
        )
        assert not any("unsupported_payer_phone_failed" in t.outcome_summary for t in record.trace)

    def test_known_upstream_code_wins_over_a_different_known_model_code(
        self, tmp_path: Path
    ) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.ESCALATE, {"code": "hold_timeout"}),
            ]
        )
        agent, pm_client, _ = make_agent(
            planner,
            tmp_path,
            PhoneCheckResult(
                success=False,
                benefit=None,
                call_reference_number=None,
                transcript=[],
                failure_reason="ivr_dead_end",
            ),
        )

        record = agent.run_case(appointment("BREVANTA_INSURANCE_UNSUPPORTED"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "ivr_dead_end"
        assert pm_client.written == []

    def test_no_upstream_failure_and_unknown_model_code_gets_safe_fallback(
        self, tmp_path: Path
    ) -> None:
        planner = ScriptedPlanner(
            [PlannedToolCall(ToolName.ESCALATE, {"code": "something_the_model_made_up"})]
        )
        agent, pm_client, _ = make_agent(planner, tmp_path)

        record = agent.run_case(appointment("CIGNA_OK_COMPLETE"))

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        # Fails closed to a fixed sentinel — never persists the model's
        # arbitrary string as if it were a real, known classification.
        assert record.escalation.code == "unrecognized_escalation_reason"
        assert "something_the_model_made_up" in record.escalation.message
        assert len(record.escalation.checklist) > 0
        assert pm_client.written == []

    def test_refusal_never_produces_an_estimate_or_write_back(self, tmp_path: Path) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(ToolName.ESCALATE, {"code": "whatever_the_model_thinks"}),
            ]
        )
        agent, pm_client, _ = make_agent(
            planner,
            tmp_path,
            PhoneCheckResult(
                success=False,
                benefit=None,
                call_reference_number=None,
                transcript=[],
                failure_reason="rep_refused",
            ),
        )

        record = agent.run_case(appointment("BREVANTA_INSURANCE_UNSUPPORTED"))

        assert record.status == CaseStatus.FLAGGED
        assert record.patient_portion is None
        assert record.verified_benefit is None
        assert record.pm_write_back_completed is False
        assert pm_client.written == []


class _FakeStediHttpResponse:
    def __init__(self, status_code: int, content: bytes) -> None:
        self.status_code = status_code
        self.content = content
        self.headers: dict[str, str] = {}


class _FakeStediHttpClient:
    """Network-free stand-in for StediEligibilityClient's HttpClient
    Protocol — returns a canned, Stedi-shaped response body without opening
    a socket. conftest.block_network would fail this file if a real one
    were attempted.
    """

    def __init__(self, content: bytes) -> None:
        self._content = content

    def post(
        self, url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float
    ) -> HttpResponse:
        return _FakeStediHttpResponse(200, self._content)


PHONE_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")


class TestRealStediClientIntegratesWithPhoneFallback:
    """Phase 5D integration audit: StediEligibilityClient only maps
    ACTIVE_COVERAGE/INACTIVE status today (deliberately — see
    payer_client.py's module docstring on unresolved API assumptions), so a
    real OK response is always benefit-incomplete and must fall back to
    phone. fixtures/phone/AMTAS00425.json (added this phase) is what makes
    that fallback possible for Stedi's own documented Ameritas mock payer
    id — without it, a live phone_insurer call for this payer would raise
    FileNotFoundError (agent.py turns that into a safe "agent_error"
    escalation, never a crash, but it's not the integration this phase is
    meant to demonstrate). This proves the real StediEligibilityClient and
    the real SimulatedPhoneClient wire together correctly through
    CaseAgent with zero network access, before the one live call this
    phase authorizes.
    """

    def test_ameritas_mock_shaped_ok_response_falls_back_to_phone_and_verifies(
        self, tmp_path: Path
    ) -> None:
        active_coverage_body = (
            b'{"plans": [{"benefits": {"statuses": [{"status": "ACTIVE_COVERAGE"}]}}]}'
        )
        stedi_client = StediEligibilityClient(
            http_client=_FakeStediHttpClient(active_coverage_body),
            api_key="test-key-not-real",
            clinic_npi="1999999984",
            clinic_name="unused — provider_name override below takes precedence",
            provider_name={"person": {"firstName": "Plaque", "lastName": "Penguin"}},
            include_service_date=False,
            max_retries=0,
        )
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
                PlannedToolCall(
                    ToolName.SUBMIT_COVERAGE,
                    {
                        "active": True,
                        "covered": True,
                        "coinsurance_percent": 0.8,
                        "deductible_remaining": 50.0,
                        "annual_max_remaining": 1500.0,
                    },
                ),
                PlannedToolCall(ToolName.WRITE_RECORD, {}),
            ]
        )
        pm_client = InMemoryPMClient()
        agent = CaseAgent(
            planner=planner,
            payer_client=stedi_client,
            phone_client=SimulatedPhoneClient(PHONE_FIXTURES_DIR),
            pm_client=pm_client,
            store=LocalJSONStore(str(tmp_path / "cases.json")),
        )

        record = agent.run_case(appointment("AMTAS00425"))

        assert record.status == CaseStatus.VERIFIED
        assert [t.tool.value for t in record.trace] == [
            "check_eligibility",
            "phone_insurer",
            "submit_coverage",
            "write_record",
        ]
        assert record.trace[0].outcome_summary == "check_eligibility -> ok"
        assert record.verified_benefit is not None
        assert record.verified_benefit.source == "phone_readback"
        assert record.call_reference_number == "REF-AMTAS-0001"
        assert len(pm_client.written) == 1
        assert record.pm_write_back_completed is True

    def test_rejected_member_lookup_cannot_trigger_phone_fallback(self, tmp_path: Path) -> None:
        # AAA 75 = subscriber not found — a definitive rejection, never
        # routed to phone regardless of what StediEligibilityClient's own
        # retry/transient logic would otherwise allow.
        rejected_body = b'{"errors": [{"code": "75"}]}'
        stedi_client = StediEligibilityClient(
            http_client=_FakeStediHttpClient(rejected_body),
            api_key="test-key-not-real",
            clinic_npi="1999999984",
            clinic_name="Synthetic Oral Surgery",
            max_retries=0,
        )
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.PHONE_INSURER, {}),
            ]
        )
        phone_client = FakePhoneClient(
            PhoneCheckResult(success=False, benefit=None, call_reference_number=None, transcript=[])
        )
        agent = CaseAgent(
            planner=planner,
            payer_client=stedi_client,
            phone_client=phone_client,
            pm_client=InMemoryPMClient(),
            store=LocalJSONStore(str(tmp_path / "cases.json")),
        )

        record = agent.run_case(appointment("AMTAS00425"))

        assert record.status == CaseStatus.FLAGGED
        assert phone_client.calls == 0
        assert any("phone_after_rejected_lookup" in t.outcome_summary for t in record.trace)
