"""Offline, zero-AWS tests for scripts/migrate_public_demo_carriers.py's
pure substitution/verification logic — the same functions --dry-run and
--apply both use to compute and check the migrated record content.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import migrate_public_demo_carriers as migrate  # noqa: E402

REAL_RECORD_A = {
    "appt_id": "DEMO-A-SUCCESS",
    "status": "verified",
    "payer_id": "METLIFE_INCOMPLETE",
    "call_reference_number": "REF-METLIFE-0001",
    "transcript": [
        "SYSTEM: Dialing METLIFE_INCOMPLETE to verify benefits for appointment DEMO-A-SUCCESS.",
        "REPRESENTATIVE: Yes, it's REF-METLIFE-0001.",
    ],
    "trace": [{"tool": "check_eligibility", "outcome_summary": "check_eligibility -> ok"}],
    "escalation": None,
    "patient_portion": {"amount": "80.00"},
}

REAL_RECORD_B = {
    "appt_id": "DEMO-B-REFUSAL",
    "status": "flagged",
    "payer_id": "DELTA_UNSUPPORTED",
    "call_reference_number": None,
    "transcript": [
        "SYSTEM: Dialing DELTA_UNSUPPORTED to verify benefits for appointment DEMO-B-REFUSAL."
    ],
    "trace": [{"tool": "escalate", "outcome_summary": "escalate -> rep_refused"}],
    "escalation": {"code": "rep_refused"},
    "patient_portion": None,
}


class TestMigrateRecordJson:
    def test_renames_metlife_payer_id_and_reference_number(self) -> None:
        old_json = json.dumps(REAL_RECORD_A)
        new_json = migrate._migrate_record_json(old_json)
        new_rec = json.loads(new_json)

        assert new_rec["payer_id"] == "HARBORVIEW_INCOMPLETE"
        assert new_rec["call_reference_number"] == "REF-HARBORVIEW-0001"
        expected_dial_line = (
            "SYSTEM: Dialing HARBORVIEW_INCOMPLETE to verify benefits "
            "for appointment DEMO-A-SUCCESS."
        )
        assert new_rec["transcript"] == [
            expected_dial_line,
            "REPRESENTATIVE: Yes, it's REF-HARBORVIEW-0001.",
        ]

    def test_renames_delta_payer_id(self) -> None:
        old_json = json.dumps(REAL_RECORD_B)
        new_json = migrate._migrate_record_json(old_json)
        new_rec = json.loads(new_json)

        assert new_rec["payer_id"] == "NORTHBAY_UNSUPPORTED"
        expected_dial_line = (
            "SYSTEM: Dialing NORTHBAY_UNSUPPORTED to verify benefits "
            "for appointment DEMO-B-REFUSAL."
        )
        assert new_rec["transcript"] == [expected_dial_line]

    def test_leaves_status_trace_escalation_patient_portion_untouched(self) -> None:
        for record in (REAL_RECORD_A, REAL_RECORD_B):
            old_json = json.dumps(record)
            new_json = migrate._migrate_record_json(old_json)
            old_rec, new_rec = json.loads(old_json), json.loads(new_json)
            for field in ("status", "trace", "escalation", "patient_portion", "appt_id"):
                assert old_rec[field] == new_rec[field], f"{field} changed for {record['appt_id']}"

    def test_is_a_no_op_on_already_migrated_content(self) -> None:
        # Fully migrated already — the whole record, not just two fields —
        # proves re-running the migration a second time is a true no-op.
        already_migrated = migrate._migrate_record_json(json.dumps(REAL_RECORD_A))
        assert migrate._migrate_record_json(already_migrated) == already_migrated


class TestAssertClean:
    def test_passes_on_migrated_content(self) -> None:
        new_json = migrate._migrate_record_json(json.dumps(REAL_RECORD_A))
        migrate._assert_clean(new_json, "DEMO-A-SUCCESS")  # must not raise

    def test_raises_if_a_banned_substring_survives(self) -> None:
        with pytest.raises(RuntimeError, match="VERIFICATION FAILED"):
            migrate._assert_clean(json.dumps(REAL_RECORD_A), "DEMO-A-SUCCESS")


class TestAllowlistAndMapping:
    def test_allowlist_is_exactly_the_three_approved_public_scenarios(self) -> None:
        assert migrate.ALLOWLISTED_APPT_IDS == (
            "DEMO-A-SUCCESS",
            "DEMO-B-REFUSAL",
            "DEMO-C-CONFLICT",
        )

    def test_payer_id_map_covers_exactly_the_two_approved_renames(self) -> None:
        assert migrate.PAYER_ID_MAP == {
            "METLIFE_INCOMPLETE": "HARBORVIEW_INCOMPLETE",
            "DELTA_UNSUPPORTED": "NORTHBAY_UNSUPPORTED",
        }
