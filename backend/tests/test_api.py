"""TDD for api.main's read-only dashboard endpoints (Phase 5B).

get_store is overridden in every test to a tmp_path-backed LocalJSONStore —
never the real demo_data/cases.json, never DynamoDB. These tests never
touch AWS or the network (conftest.block_network would fail them if they
did).
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from coverage_agent.api.main import app, get_store
from coverage_agent.config import Settings
from coverage_agent.models import (
    CaseRecord,
    CaseStatus,
    DataSourceType,
    EscalationReason,
)
from coverage_agent.store import DynamoDBStore, LocalJSONStore


def _store(tmp_path: Path) -> LocalJSONStore:
    return LocalJSONStore(str(tmp_path / "cases.json"))


def _client(store: LocalJSONStore) -> TestClient:
    app.dependency_overrides[get_store] = lambda: store
    return TestClient(app)


def make_verified_record(appt_id: str, updated_at: str) -> CaseRecord:
    return CaseRecord(
        appt_id=appt_id,
        status=CaseStatus.VERIFIED,
        data_source=DataSourceType.SYNTHETIC_DEMO,
        payer_id="CIGNA_OK_COMPLETE",
        procedure_codes=["D7140"],
        trace=[],
        updated_at=updated_at,  # type: ignore[arg-type]
    )


def make_flagged_record(appt_id: str, updated_at: str) -> CaseRecord:
    return CaseRecord(
        appt_id=appt_id,
        status=CaseStatus.FLAGGED,
        data_source=DataSourceType.SYNTHETIC_DEMO,
        payer_id="DELTA_UNSUPPORTED",
        procedure_codes=["D7140"],
        escalation=EscalationReason(code="rep_refused", message="x", checklist=["call manually"]),
        trace=[],
        updated_at=updated_at,  # type: ignore[arg-type]
    )


class TestHealth:
    def test_health_ok(self, tmp_path: Path) -> None:
        client = _client(_store(tmp_path))
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        app.dependency_overrides.clear()


class TestListCasesEmptyState:
    def test_empty_store_returns_empty_list(self, tmp_path: Path) -> None:
        client = _client(_store(tmp_path))
        response = client.get("/cases")

        assert response.status_code == 200
        assert response.json() == []
        app.dependency_overrides.clear()


class TestListCasesPopulated:
    def test_returns_every_case_sorted_newest_first(self, tmp_path: Path) -> None:
        store = _store(tmp_path)
        store.put(make_verified_record("A1", "2026-01-01T00:00:00+00:00"))
        store.put(make_flagged_record("A2", "2026-02-01T00:00:00+00:00"))
        client = _client(store)

        response = client.get("/cases")

        assert response.status_code == 200
        body = response.json()
        assert [c["appt_id"] for c in body] == ["A2", "A1"]  # newest first
        assert body[0]["status"] == "flagged"
        assert body[1]["status"] == "verified"
        app.dependency_overrides.clear()

    def test_case_without_updated_at_does_not_crash_sort(self, tmp_path: Path) -> None:
        store = _store(tmp_path)
        store.put(CaseRecord(appt_id="NO-TS", status=CaseStatus.FLAGGED, trace=[]))
        client = _client(store)

        response = client.get("/cases")

        assert response.status_code == 200
        assert len(response.json()) == 1
        app.dependency_overrides.clear()


class TestGetCaseDetail:
    def test_found_case_returns_full_record(self, tmp_path: Path) -> None:
        store = _store(tmp_path)
        store.put(make_verified_record("A1", "2026-01-01T00:00:00+00:00"))
        client = _client(store)

        response = client.get("/cases/A1")

        assert response.status_code == 200
        body = response.json()
        assert body["appt_id"] == "A1"
        assert body["payer_id"] == "CIGNA_OK_COMPLETE"
        app.dependency_overrides.clear()

    def test_missing_case_returns_404(self, tmp_path: Path) -> None:
        client = _client(_store(tmp_path))

        response = client.get("/cases/does-not-exist")

        assert response.status_code == 404
        assert "does-not-exist" in response.json()["detail"]
        app.dependency_overrides.clear()


class TestGetStoreSelection:
    """get_store() itself — the real, unoverridden dependency function —
    never constructs DynamoDBStore unless a table name is configured
    (keeps `uvicorn coverage_agent.api.main:app` AWS-free by default).
    """

    def test_no_table_name_selects_local_json_store(self) -> None:
        settings = Settings(table_name=None)
        store = get_store(settings)
        assert isinstance(store, LocalJSONStore)

    def test_table_name_configured_selects_dynamodb_store(self) -> None:
        settings = Settings(table_name="some-table", aws_region="us-west-2")
        store = get_store(settings)
        assert isinstance(store, DynamoDBStore)
        assert store.table_name == "some-table"


class TestNoPhiInApiResponses:
    def test_case_detail_never_exposes_patient_identifiers(self, tmp_path: Path) -> None:
        """CaseRecord structurally never carries patient_name/dob/member_id
        (see models.py) — this asserts that invariant at the API boundary
        too, since the dashboard is the one place this data could leak to
        if the model ever regained those fields by mistake.
        """
        store = _store(tmp_path)
        store.put(make_verified_record("A1", "2026-01-01T00:00:00+00:00"))
        client = _client(store)

        response = client.get("/cases/A1")

        body_text = response.text
        for forbidden in ("patient_name", "patient_dob", "member_id"):
            assert forbidden not in body_text
        app.dependency_overrides.clear()
