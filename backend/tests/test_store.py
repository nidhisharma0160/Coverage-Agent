"""TDD for store.LocalJSONStore — the offline/test persistence backend
(docs/IMPLEMENTATION_PLAN.md Phase 1). Written before the implementation.
"""

from __future__ import annotations

from pathlib import Path

from coverage_agent.models import CaseRecord, CaseStatus
from coverage_agent.store import LocalJSONStore


def make_record(appt_id: str, status: CaseStatus = CaseStatus.VERIFIED) -> CaseRecord:
    return CaseRecord(appt_id=appt_id, status=status, trace=[])


class TestLocalJSONStorePutAndGet:
    def test_get_missing_record_returns_none(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))

        assert store.get("does-not-exist") is None

    def test_put_then_get_round_trips(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))
        record = make_record("A1")
        store.put(record)

        fetched = store.get("A1")

        assert fetched is not None
        assert fetched.appt_id == "A1"
        assert fetched.status == CaseStatus.VERIFIED

    def test_put_creates_file_if_missing(self, tmp_path: Path) -> None:
        path = tmp_path / "nested" / "cases.json"
        store = LocalJSONStore(str(path))
        store.put(make_record("A1"))

        assert path.exists()

    def test_put_overwrites_existing_record_with_same_appt_id(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))
        store.put(make_record("A1", status=CaseStatus.IN_PROGRESS))
        store.put(make_record("A1", status=CaseStatus.VERIFIED))

        fetched = store.get("A1")
        assert fetched is not None
        assert fetched.status == CaseStatus.VERIFIED

    def test_put_preserves_other_records(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))
        store.put(make_record("A1"))
        store.put(make_record("A2"))

        assert store.get("A1") is not None
        assert store.get("A2") is not None


class TestLocalJSONStoreListAll:
    def test_list_all_on_empty_store(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))

        assert store.list_all() == []

    def test_list_all_returns_every_record(self, tmp_path: Path) -> None:
        store = LocalJSONStore(str(tmp_path / "cases.json"))
        store.put(make_record("A1"))
        store.put(make_record("A2"))

        records = store.list_all()

        assert {r.appt_id for r in records} == {"A1", "A2"}


class TestLocalJSONStorePersistsAcrossInstances:
    def test_new_store_instance_reads_previously_written_data(self, tmp_path: Path) -> None:
        path = str(tmp_path / "cases.json")
        LocalJSONStore(path).put(make_record("A1"))

        reloaded = LocalJSONStore(path)
        assert reloaded.get("A1") is not None


