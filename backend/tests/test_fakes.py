"""Sanity checks for the test doubles in tests/fakes.py — these aren't
business logic, but agent.py's guard tests depend on them behaving exactly as
documented, so a quick direct check is cheap insurance.
"""

from __future__ import annotations

from datetime import date

import pytest

from coverage_agent.models import CaseRecord, CaseStatus, ModelBrief, ToolName
from coverage_agent.phone.verifier import PhoneCheckResult
from coverage_agent.planner import CaseContext, PlannedToolCall

from .fakes import (
    AlwaysFailingPMClient,
    CallableScriptedPlanner,
    FakePhoneClient,
    InMemoryPMClient,
    RaisingPlanner,
    ScriptedPlanner,
)


def context() -> CaseContext:
    brief = ModelBrief(
        appt_id="A1", payer_id="X", procedure_codes=["D7140"], visit_date=date(2026, 10, 12)
    )
    return CaseContext(brief=brief, history=[])


class TestScriptedPlanner:
    def test_returns_script_entries_in_order(self) -> None:
        planner = ScriptedPlanner(
            [
                PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
                PlannedToolCall(ToolName.ESCALATE, {"code": "x"}),
            ]
        )

        first = planner.next_action(context())
        second = planner.next_action(context())

        assert first.tool == ToolName.CHECK_ELIGIBILITY
        assert second.tool == ToolName.ESCALATE

    def test_repeats_last_entry_by_default(self) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {})])
        planner.next_action(context())

        again = planner.next_action(context())
        assert again.tool == ToolName.CHECK_ELIGIBILITY

    def test_raises_when_repeat_last_is_false_and_exhausted(self) -> None:
        planner = ScriptedPlanner([PlannedToolCall(ToolName.ESCALATE, {})], repeat_last=False)
        planner.next_action(context())

        with pytest.raises(IndexError):
            planner.next_action(context())


class TestRaisingPlanner:
    def test_raises_default_exception(self) -> None:
        planner = RaisingPlanner()
        with pytest.raises(RuntimeError):
            planner.next_action(context())

    def test_raises_custom_exception(self) -> None:
        planner = RaisingPlanner(ValueError("boom"))
        with pytest.raises(ValueError):
            planner.next_action(context())


class TestCallableScriptedPlanner:
    def test_delegates_to_function(self) -> None:
        planner = CallableScriptedPlanner(lambda ctx: PlannedToolCall(ToolName.ESCALATE, {}))
        result = planner.next_action(context())

        assert result.tool == ToolName.ESCALATE


class TestFakePhoneClient:
    def test_returns_canned_result(self) -> None:
        canned = PhoneCheckResult(
            success=True, benefit=None, call_reference_number="REF1", transcript=[]
        )
        client = FakePhoneClient(canned)

        result = client.verify(
            ModelBrief(
                appt_id="A1", payer_id="X", procedure_codes=[], visit_date=date(2026, 10, 12)
            )
        )

        assert result is canned


class TestInMemoryPMClient:
    def test_records_writes(self) -> None:
        client = InMemoryPMClient()
        record = CaseRecord(appt_id="A1", status=CaseStatus.VERIFIED)

        client.write_record(record)

        assert client.written == [record]


class TestAlwaysFailingPMClient:
    def test_raises_on_write(self) -> None:
        client = AlwaysFailingPMClient()
        with pytest.raises(RuntimeError):
            client.write_record(CaseRecord(appt_id="A1", status=CaseStatus.VERIFIED))
