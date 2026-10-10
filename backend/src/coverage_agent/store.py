"""Case record persistence interface.

Implementations:
  - LocalJSONStore: no AWS needed, used for offline runs/tests (Phase 1).
  - DynamoDBStore: table keyed on appt_id (Phase 4).
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from coverage_agent.models import CaseRecord


class Store(ABC):
    @abstractmethod
    def put(self, record: CaseRecord) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, appt_id: str) -> CaseRecord | None:
        raise NotImplementedError

    @abstractmethod
    def list_all(self) -> list[CaseRecord]:
        raise NotImplementedError


class LocalJSONStore(Store):
    """JSON-file-backed store for offline runs. Keyed on appt_id, matching
    DynamoDBStore's key so swapping implementations (Phase 4) changes nothing
    about how agent.py uses the Store interface. Unlike DynamoDBStore, put()
    here is always a plain overwrite — no conditional-write protection — on
    purpose: this store exists for offline demos/tests re-running the same
    appt_id repeatedly, not for guarding against concurrent/duplicate
    production writes.
    """

    def __init__(self, path: str):
        self.path = path

    def _read_all(self) -> dict[str, CaseRecord]:
        file_path = Path(self.path)
        if not file_path.exists():
            return {}
        raw = json.loads(file_path.read_text())
        return {appt_id: CaseRecord.model_validate(data) for appt_id, data in raw.items()}

    def _write_all(self, records: dict[str, CaseRecord]) -> None:
        file_path = Path(self.path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        serializable = {
            appt_id: record.model_dump(mode="json") for appt_id, record in records.items()
        }
        file_path.write_text(json.dumps(serializable, indent=2))

    def put(self, record: CaseRecord) -> None:
        records = self._read_all()
        records[record.appt_id] = record
        self._write_all(records)

    def get(self, appt_id: str) -> CaseRecord | None:
        return self._read_all().get(appt_id)

    def list_all(self) -> list[CaseRecord]:
        return list(self._read_all().values())


class CaseVersionConflictError(Exception):
    """Raised by DynamoDBStore.put() when an existing record for this
    appt_id would be overwritten with DIFFERENT content. This is the
    "prevent accidental overwrites and inconsistent case transitions"
    guard: in normal operation, agent.py's run_case() calls store.put()
    exactly once per case, with its final (terminal) CaseRecord — a second,
    differing put() for the same appt_id means something re-processed a
    case that was already finalized (e.g. a duplicate/retried run), which
    must surface loudly rather than silently clobber the first outcome. A
    retry that writes the SAME content is harmless and succeeds silently.
    """

    def __init__(self, appt_id: str):
        self.appt_id = appt_id
        super().__init__(
            f"Refusing to overwrite existing case record for appt_id={appt_id!r} "
            "with different content — call get() first if this is intentional."
        )


class DynamoDBStore(Store):
    """DynamoDB-backed store, a single small table keyed on appt_id (on-demand
    billing — no provisioned capacity to manage or pay for at rest).

    Persists exactly the same CaseRecord contract LocalJSONStore does
    (status, data_source, plan_type, patient_portion, escalation, trace,
    call_reference_number, transcript) as one JSON blob attribute, plus a
    few store-level-only bookkeeping attributes (updated_at, a projected
    status for cheap filtering) that are never part of the CaseRecord model
    itself. CaseRecord already never carries raw patient identifiers, API
    keys, or raw Stedi responses (see models.py / payer_client.py /
    phone/dialogue.py) — this store adds no new PHI exposure, it just
    serializes the same structure LocalJSONStore already does.

    The boto3 resource is never constructed at import time or in __init__ —
    only lazily, on first use — so constructing this with an injected fake
    (or exercising it inside a moto mock_aws context, which patches boto3
    itself) never requires real AWS credentials. profile_name is never
    hardcoded: pass it explicitly or leave it None for boto3's default
    credential chain.
    """

    def __init__(
        self,
        table_name: str,
        region: str,
        profile_name: str | None = None,
        resource: Any = None,
    ):
        self.table_name = table_name
        self.region = region
        self._profile_name = profile_name
        self._resource = resource
        self._table: Any = None

    def _get_table(self) -> Any:
        if self._table is None:
            if self._resource is None:
                import boto3

                session = boto3.Session(profile_name=self._profile_name)
                self._resource = session.resource("dynamodb", region_name=self.region)
            self._table = self._resource.Table(self.table_name)
        return self._table

    def put(self, record: CaseRecord) -> None:
        import botocore.exceptions

        record_json = json.dumps(record.model_dump(mode="json"), sort_keys=True)
        item = {
            "appt_id": record.appt_id,
            "status": record.status.value,
            "data_source": record.data_source.value if record.data_source else None,
            "updated_at": datetime.now(UTC).isoformat(),
            "record_json": record_json,
        }

        try:
            self._get_table().put_item(
                Item=item,
                ConditionExpression=(
                    "attribute_not_exists(appt_id) OR record_json = :new_record_json"
                ),
                ExpressionAttributeValues={":new_record_json": record_json},
            )
        except botocore.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise CaseVersionConflictError(record.appt_id) from exc
            raise

    def get(self, appt_id: str) -> CaseRecord | None:
        response = self._get_table().get_item(Key={"appt_id": appt_id})
        item = response.get("Item")
        if item is None:
            return None
        return CaseRecord.model_validate(json.loads(item["record_json"]))

    def list_all(self) -> list[CaseRecord]:
        table = self._get_table()
        records: list[CaseRecord] = []
        response = table.scan()
        while True:
            for item in response.get("Items", []):
                records.append(CaseRecord.model_validate(json.loads(item["record_json"])))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            response = table.scan(ExclusiveStartKey=last_key)
        return records
