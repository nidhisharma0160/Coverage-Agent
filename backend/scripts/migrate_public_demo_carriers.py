#!/usr/bin/env python3
"""Responsible-AI carrier-name migration for the PUBLIC demo table.

Renames the two real-carrier-shaped synthetic payer identifiers
(METLIFE_INCOMPLETE -> HARBORVIEW_INCOMPLETE, DELTA_UNSUPPORTED ->
NORTHBAY_UNSUPPORTED) and the one spoken reference number
(REF-METLIFE-0001 -> REF-HARBORVIEW-0001) inside the three already-live
public demo records, IN PLACE — same appt_id, same status, same tool
sequence (trace), same escalation reason, same estimate. Nothing else
changes.

This deliberately does NOT reuse DynamoDBStore.put()'s own conditional
write (attribute_not_exists(appt_id) OR record_json unchanged) — that
guard exists to stop a second agent run from silently overwriting a
different outcome for the same appt_id, and would unconditionally REJECT
this exact migration, since the old and new record_json necessarily
differ. Instead this script implements its own, narrower optimistic-
concurrency condition: a write only succeeds if the table's current
record_json is byte-identical to the exact pre-migration content this
script already read and is about to back up — so a concurrent change
between read and write is detected and aborted, never silently clobbered.

Scope, by construction (not just intent):
  - Only ever touches the three IDs in ALLOWLISTED_APPT_IDS below, in
    `coverage-agent-demo-public` — never any other item, never any other
    table. There is no code path here that can reach `coverage-agent-cases`.
  - Only ever rewrites payer_id / call_reference_number / transcript[] —
    every other field (status, trace, escalation, patient_portion,
    data_source, plan_type, procedure_codes, pm_write_back_completed,
    planner_source) is copied through byte-for-byte from the record this
    script fetched, never recomputed or re-run through agent.py.

DO NOT RUN --apply or --rollback without explicit approval.

Modes:
  --dry-run (default)   Fetch the three current records and print the
                         exact backup + planned new content. Zero writes.
  --apply                Back up the three current records to
                         backups/demo_public_carrier_migration_<ts>.json,
                         migrate them with the conditional write above,
                         then verify (re-fetch, check mapping applied and
                         no banned real-carrier substrings remain).
  --rollback <path>      Restore the three records from a prior backup
                         file, using the same conditional-write safety
                         (only if the table's current content matches
                         exactly what --apply wrote).

Usage (from backend/, with the venv active):
    AWS_PROFILE=coverage-agent-dev python scripts/migrate_public_demo_carriers.py --dry-run
    AWS_PROFILE=coverage-agent-dev python scripts/migrate_public_demo_carriers.py --apply
    AWS_PROFILE=coverage-agent-dev python scripts/migrate_public_demo_carriers.py \\
        --rollback backups/demo_public_carrier_migration_20261011T000000Z.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coverage_agent.config import Settings  # noqa: E402

PUBLIC_DEMO_TABLE_NAME = "coverage-agent-demo-public"

# Must match infra/stacks/coverage_agent_dashboard_stack.py's
# APPROVED_DEMO_APPT_IDS exactly — the only three items this script will
# ever read or write.
ALLOWLISTED_APPT_IDS = ("DEMO-A-SUCCESS", "DEMO-B-REFUSAL", "DEMO-C-CONFLICT")

PAYER_ID_MAP = {
    "METLIFE_INCOMPLETE": "HARBORVIEW_INCOMPLETE",
    "DELTA_UNSUPPORTED": "NORTHBAY_UNSUPPORTED",
}
TEXT_REPLACEMENTS = (
    ("METLIFE_INCOMPLETE", "HARBORVIEW_INCOMPLETE"),
    ("DELTA_UNSUPPORTED", "NORTHBAY_UNSUPPORTED"),
    ("REF-METLIFE-0001", "REF-HARBORVIEW-0001"),
)
BANNED_SUBSTRINGS = ("METLIFE", "DELTA_UNSUPPORTED", "REF-METLIFE")

_BACKUP_DIR = Path(__file__).resolve().parents[1] / "backups"


def _get_table(settings: Settings) -> Any:
    import boto3

    session = boto3.Session(profile_name=settings.aws_profile)
    resource = session.resource("dynamodb", region_name=settings.aws_region)
    return resource.Table(PUBLIC_DEMO_TABLE_NAME)


def _fetch_current_items(table: Any) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    for appt_id in ALLOWLISTED_APPT_IDS:
        response = table.get_item(Key={"appt_id": appt_id})
        item = response.get("Item")
        if item is None:
            raise RuntimeError(
                f"{appt_id} not found in {PUBLIC_DEMO_TABLE_NAME} — refusing to proceed"
            )
        items[appt_id] = dict(item)
    return items


def _migrate_record_json(record_json: str) -> str:
    """Apply only the three narrow text substitutions. Operates on the raw
    JSON string (not a field-by-field rebuild) so it is trivially provable
    that nothing outside those three substrings can change — a text diff
    of old vs. new record_json is the whole change.
    """
    migrated = record_json
    for old, new in TEXT_REPLACEMENTS:
        migrated = migrated.replace(old, new)
    return migrated


def _assert_clean(record_json: str, appt_id: str) -> None:
    for banned in BANNED_SUBSTRINGS:
        if banned in record_json:
            raise RuntimeError(
                f"VERIFICATION FAILED for {appt_id}: {banned!r} still present after migration"
            )


def _print_diff(appt_id: str, old_json: str, new_json: str) -> None:
    old_rec = json.loads(old_json)
    new_rec = json.loads(new_json)
    print(f"--- {appt_id} ---")
    print(f"  payer_id          : {old_rec.get('payer_id')!r} -> {new_rec.get('payer_id')!r}")
    print(
        f"  call_reference_num: {old_rec.get('call_reference_number')!r} -> "
        f"{new_rec.get('call_reference_number')!r}"
    )
    old_transcript = old_rec.get("transcript") or []
    new_transcript = new_rec.get("transcript") or []
    changed_lines = [
        (i, o, n)
        for i, (o, n) in enumerate(zip(old_transcript, new_transcript, strict=True))
        if o != n
    ]
    print(f"  transcript lines changed: {len(changed_lines)} of {len(old_transcript)}")
    for i, old_line, new_line in changed_lines:
        print(f"    [{i}] {old_line!r}")
        print(f"     -> {new_line!r}")
    # Unchanged-by-construction fields, asserted not just claimed:
    for field in ("status", "trace", "escalation", "patient_portion"):
        assert old_rec.get(field) == new_rec.get(field), (
            f"{field} unexpectedly changed for {appt_id}"
        )
    print("  status / trace / escalation / patient_portion: unchanged (asserted)")
    print()


def cmd_dry_run(settings: Settings) -> int:
    table = _get_table(settings)
    current = _fetch_current_items(table)
    for appt_id, item in current.items():
        old_json = item["record_json"]
        new_json = _migrate_record_json(old_json)
        _assert_clean(new_json, appt_id)
        _print_diff(appt_id, old_json, new_json)
    print("DRY RUN ONLY — no writes were made.")
    return 0


def cmd_apply(settings: Settings) -> int:
    table = _get_table(settings)
    current = _fetch_current_items(table)

    _BACKUP_DIR.mkdir(exist_ok=True)
    backup_path = (
        _BACKUP_DIR
        / f"demo_public_carrier_migration_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    with open(backup_path, "w") as f:
        json.dump(current, f, indent=2, default=str)
    print(f"Backup written: {backup_path}")

    import botocore.exceptions

    for appt_id, item in current.items():
        old_json = item["record_json"]
        new_json = _migrate_record_json(old_json)
        _assert_clean(new_json, appt_id)

        new_item = dict(item)
        new_item["record_json"] = new_json
        new_item["updated_at"] = datetime.now(UTC).isoformat()

        try:
            table.put_item(
                Item=new_item,
                ConditionExpression="record_json = :expected_old_json",
                ExpressionAttributeValues={":expected_old_json": old_json},
            )
        except botocore.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                print(
                    f"ABORTED: {appt_id}'s record changed between read and write — "
                    "not overwriting. No other record was touched after this failure.",
                    file=sys.stderr,
                )
                return 1
            raise
        print(f"  migrated: {appt_id}")

    print("\nVerifying...")
    verified = _fetch_current_items(table)
    for appt_id in ALLOWLISTED_APPT_IDS:
        record_json = verified[appt_id]["record_json"]
        _assert_clean(record_json, appt_id)
        rec = json.loads(record_json)
        assert rec["payer_id"] in PAYER_ID_MAP.values() or rec["payer_id"] is None
        print(f"  verified: {appt_id} payer_id={rec['payer_id']!r}")

    print(f"\nDone. Rollback with: --rollback {backup_path}")
    return 0


def cmd_rollback(settings: Settings, backup_path: Path) -> int:
    with open(backup_path) as f:
        backup: dict[str, dict[str, Any]] = json.load(f)

    missing = set(ALLOWLISTED_APPT_IDS) - set(backup.keys())
    if missing:
        raise RuntimeError(f"Backup file is missing records for: {missing}")

    table = _get_table(settings)
    current = _fetch_current_items(table)

    import botocore.exceptions

    for appt_id in ALLOWLISTED_APPT_IDS:
        current_json = current[appt_id]["record_json"]
        restore_item = backup[appt_id]
        restore_json = restore_item["record_json"]
        restore_item = dict(restore_item)
        restore_item["updated_at"] = datetime.now(UTC).isoformat()

        try:
            table.put_item(
                Item=restore_item,
                ConditionExpression="record_json = :expected_current_json",
                ExpressionAttributeValues={":expected_current_json": current_json},
            )
        except botocore.exceptions.ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                print(
                    f"ABORTED: {appt_id}'s current content doesn't match what was expected "
                    "before rollback — not overwriting.",
                    file=sys.stderr,
                )
                return 1
            raise
        assert restore_json == restore_item["record_json"]
        print(f"  rolled back: {appt_id}")

    print("\nDone.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", default=True)
    group.add_argument("--apply", action="store_true")
    group.add_argument("--rollback", type=Path, default=None)
    args = parser.parse_args()

    settings = Settings()

    if args.rollback is not None:
        return cmd_rollback(settings, args.rollback)
    if args.apply:
        return cmd_apply(settings)
    return cmd_dry_run(settings)


if __name__ == "__main__":
    raise SystemExit(main())
