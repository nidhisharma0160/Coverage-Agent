"""TDD for pm_client.MockPMClient — the minimal in-memory practice-
management write-back stand-in built for Phase 5A's integration demo.
"""

from __future__ import annotations

from coverage_agent.models import CaseRecord, CaseStatus
from coverage_agent.pm_client import MockPMClient


def make_record(appt_id: str) -> CaseRecord:
    return CaseRecord(appt_id=appt_id, status=CaseStatus.VERIFIED, trace=[])


class TestMockPMClient:
    def test_starts_empty(self) -> None:
        client = MockPMClient()
        assert client.written == []

    def test_write_record_records_it(self) -> None:
        client = MockPMClient()
        record = make_record("A1")
        client.write_record(record)

        assert client.written == [record]

    def test_multiple_writes_accumulate_in_order(self) -> None:
        client = MockPMClient()
        first = make_record("A1")
        second = make_record("A2")

        client.write_record(first)
        client.write_record(second)

        assert client.written == [first, second]
