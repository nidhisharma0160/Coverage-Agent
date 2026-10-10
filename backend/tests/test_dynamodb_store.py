"""TDD for store.DynamoDBStore (Phase 4) — exercised against moto's fake
DynamoDB, never a real AWS account. conftest.block_network would fail this
file if moto's interception ever let a real socket open.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import boto3
import pytest
from moto import mock_aws

from coverage_agent.models import (
    CaseRecord,
    CaseStatus,
    DataSourceType,
    EscalationReason,
    PatientPortion,
    PlanType,
)
from coverage_agent.store import CaseVersionConflictError, DynamoDBStore

TABLE_NAME = "test-coverage-agent-cases"
REGION = "us-west-2"


def _create_table(client: Any) -> None:
    client.create_table(
        TableName=TABLE_NAME,
        KeySchema=[{"AttributeName": "appt_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "appt_id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture
def table_name() -> Iterator[str]:
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)
        _create_table(client)
        yield TABLE_NAME


def make_record(
    appt_id: str,
    status: CaseStatus = CaseStatus.VERIFIED,
    data_source: DataSourceType = DataSourceType.SYNTHETIC_DEMO,
) -> CaseRecord:
    return CaseRecord(appt_id=appt_id, status=status, data_source=data_source, trace=[])


def make_verified_record(appt_id: str) -> CaseRecord:
    return CaseRecord(
        appt_id=appt_id,
        status=CaseStatus.VERIFIED,
        data_source=DataSourceType.SYNTHETIC_DEMO,
        plan_type=PlanType.DENTAL,
        patient_portion=PatientPortion(
            plan_type=PlanType.DENTAL,
            amount=Decimal("30.00"),
            is_synthetic_estimate=True,
            basis="test basis",
        ),
        call_reference_number="REF-0001",
        transcript=["disclosure line", "benefit confirmed"],
        trace=[],
    )


def make_flagged_record(appt_id: str) -> CaseRecord:
    return CaseRecord(
        appt_id=appt_id,
        status=CaseStatus.FLAGGED,
        data_source=DataSourceType.SYNTHETIC_DEMO,
        escalation=EscalationReason(
            code="field_mismatch", message="mismatch", checklist=["check x"], disputed_fields=["x"]
        ),
        trace=[],
    )


class TestPutAndGet:
    def test_get_missing_record_returns_none(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        assert store.get("does-not-exist") is None

    def test_put_then_get_round_trips(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_record("A1"))

        fetched = store.get("A1")
        assert fetched is not None
        assert fetched.appt_id == "A1"
        assert fetched.status == CaseStatus.VERIFIED

    def test_put_round_trips_a_full_verified_record(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        original = make_verified_record("A1")
        store.put(original)

        fetched = store.get("A1")
        assert fetched is not None
        assert fetched.patient_portion is not None
        assert fetched.patient_portion.amount == original.patient_portion.amount  # type: ignore[union-attr]
        assert fetched.call_reference_number == "REF-0001"
        assert fetched.transcript == ["disclosure line", "benefit confirmed"]

    def test_put_round_trips_a_flagged_record_with_escalation(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_flagged_record("A1"))

        fetched = store.get("A1")
        assert fetched is not None
        assert fetched.status == CaseStatus.FLAGGED
        assert fetched.escalation is not None
        assert fetched.escalation.code == "field_mismatch"
        assert fetched.escalation.disputed_fields == ["x"]


class TestListAll:
    def test_list_all_on_empty_table(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        assert store.list_all() == []

    def test_list_all_returns_every_record(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_record("A1"))
        store.put(make_record("A2"))

        records = store.list_all()
        assert {r.appt_id for r in records} == {"A1", "A2"}

    def test_list_all_paginates_using_last_evaluated_key(self) -> None:
        """Exercised with an injected fake table (not moto, which would
        need an unrealistically large dataset to actually paginate) to
        prove the LastEvaluatedKey loop in list_all() is correct.
        """
        import json

        page_1_item = {"record_json": json.dumps(make_record("A1").model_dump(mode="json"))}
        page_2_item = {"record_json": json.dumps(make_record("A2").model_dump(mode="json"))}

        class _FakeTable:
            def __init__(self) -> None:
                self.scan_calls: list[dict[str, Any]] = []

            def scan(self, **kwargs: Any) -> dict[str, Any]:
                self.scan_calls.append(kwargs)
                if "ExclusiveStartKey" not in kwargs:
                    return {"Items": [page_1_item], "LastEvaluatedKey": {"appt_id": "A1"}}
                return {"Items": [page_2_item]}

        class _FakeResource:
            def __init__(self, table: _FakeTable) -> None:
                self._table = table

            def Table(self, name: str) -> _FakeTable:  # noqa: N802 - matches boto3's API
                return self._table

        fake_table = _FakeTable()
        store = DynamoDBStore(
            table_name="unused", region=REGION, resource=_FakeResource(fake_table)
        )

        records = store.list_all()

        assert {r.appt_id for r in records} == {"A1", "A2"}
        assert len(fake_table.scan_calls) == 2
        assert fake_table.scan_calls[1]["ExclusiveStartKey"] == {"appt_id": "A1"}


class TestConditionalWriteProtection:
    def test_second_put_with_identical_content_succeeds_silently(self, table_name: str) -> None:
        """A retried write of the exact same final outcome (e.g. a task
        retrying after a transient failure that happened AFTER the DB
        write succeeded) must not be treated as a conflict.
        """
        store = DynamoDBStore(table_name=table_name, region=REGION)
        record = make_verified_record("A1")
        store.put(record)
        store.put(record)  # no exception

        assert store.get("A1") is not None

    def test_second_put_with_different_content_raises_conflict(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_verified_record("A1"))

        with pytest.raises(CaseVersionConflictError):
            store.put(make_flagged_record("A1"))

    def test_conflict_does_not_overwrite_the_original_record(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_verified_record("A1"))
        try:
            store.put(make_flagged_record("A1"))
        except CaseVersionConflictError:
            pass

        fetched = store.get("A1")
        assert fetched is not None
        assert fetched.status == CaseStatus.VERIFIED  # original outcome preserved

    def test_different_appt_ids_never_conflict(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_verified_record("A1"))
        store.put(make_flagged_record("A2"))  # no exception — different key

        assert store.get("A1") is not None
        assert store.get("A2") is not None


class TestOtherDynamoDBErrorsPropagateUnchanged:
    def test_non_conditional_check_client_error_is_not_converted_to_conflict(self) -> None:
        import botocore.exceptions

        class _FakeTable:
            def put_item(self, **kwargs: Any) -> None:
                raise botocore.exceptions.ClientError(
                    error_response={"Error": {"Code": "ProvisionedThroughputExceededException"}},
                    operation_name="PutItem",
                )

        class _FakeResource:
            def Table(self, name: str) -> _FakeTable:  # noqa: N802
                return _FakeTable()

        store = DynamoDBStore(table_name="x", region=REGION, resource=_FakeResource())

        with pytest.raises(botocore.exceptions.ClientError) as exc_info:
            store.put(make_record("A1"))
        assert not isinstance(exc_info.value, CaseVersionConflictError)


class TestNoRawPatientDataPersisted:
    def test_stored_item_never_contains_forbidden_identifiers(self, table_name: str) -> None:
        """CaseRecord structurally never carries patient_name/patient_dob/
        member_id/API keys (see models.py) — this is a regression guard on
        the actual bytes written to DynamoDB, not just on the Pydantic
        contract, in case a future field addition ever threatens that.
        """
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_verified_record("A1"))

        raw_client = boto3.client("dynamodb", region_name=REGION)
        raw_item = raw_client.get_item(TableName=table_name, Key={"appt_id": {"S": "A1"}})["Item"]
        blob = str(raw_item)

        for forbidden in ("patient_name", "patient_dob", "member_id", "STEDI_API_KEY", "api_key"):
            assert forbidden not in blob

    def test_stored_item_has_expected_bookkeeping_attributes(self, table_name: str) -> None:
        store = DynamoDBStore(table_name=table_name, region=REGION)
        store.put(make_verified_record("A1"))

        raw_client = boto3.client("dynamodb", region_name=REGION)
        raw_item = raw_client.get_item(TableName=table_name, Key={"appt_id": {"S": "A1"}})["Item"]

        assert raw_item["status"]["S"] == "verified"
        assert raw_item["data_source"]["S"] == "synthetic_demo"
        assert "updated_at" in raw_item
        assert "record_json" in raw_item


class TestLazyResourceConstruction:
    def test_injected_resource_is_used_without_constructing_real_boto3(self) -> None:
        calls: list[str] = []

        class _FakeTable:
            def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:  # noqa: N803
                calls.append("get_item")
                return {}

        class _FakeResource:
            def Table(self, name: str) -> _FakeTable:  # noqa: N802
                calls.append(f"Table:{name}")
                return _FakeTable()

        store = DynamoDBStore(table_name="x", region=REGION, resource=_FakeResource())
        result = store.get("A1")

        assert result is None
        assert calls == ["Table:x", "get_item"]
