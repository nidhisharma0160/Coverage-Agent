#!/usr/bin/env python3
"""Runnable demo: Coverage Agent's voice-enabled simulated insurer phone
call, in three scenarios (successful fallback, incomplete verification,
insurer/model disagreement).

        ============================================
                SIMULATED INSURER CALL
        ============================================

Every phone interaction shown here is scripted and synthetic — not a real
insurer, not a real patient, not real telephony. Amazon Polly (when run with
--live) only renders the already-decided conversation as audio; it has no
influence whatsoever on the verification outcome, which is computed first
and never touched afterward.

Usage (from backend/, with the venv active):
    python scripts/demo_phone_call.py          # mock audio, no AWS calls
    python scripts/demo_phone_call.py --live   # real Amazon Polly (needs AWS
                                                 # credentials and explicit
                                                 # approval — see CLAUDE.md)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from coverage_agent.agent import CaseAgent  # noqa: E402
from coverage_agent.models import (  # noqa: E402
    Appointment,
    CaseRecord,
    CaseStatus,
    DataSourceType,
    ModelBrief,
    ToolName,
)
from coverage_agent.payer_client import FixtureClient  # noqa: E402
from coverage_agent.phone.speech import (  # noqa: E402
    MockSpeechAdapter,
    PollySpeechAdapter,
    SpeechAdapter,
    voice_for_speaker,
)
from coverage_agent.phone.verifier import (  # noqa: E402
    PhoneCheckResult,
    PhoneClient,
    SimulatedPhoneClient,
)
from coverage_agent.planner import CaseContext, PlannedToolCall, Planner  # noqa: E402
from coverage_agent.pm_client import PMClient  # noqa: E402
from coverage_agent.store import LocalJSONStore  # noqa: E402

STEDI_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "stedi")
PHONE_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")

BANNER = "=" * 60

_CLEAN_SUBMIT_ARGS = {
    "active": True,
    "covered": True,
    "coinsurance_percent": 0.8,
    "deductible_remaining": 50.0,
    "annual_max_remaining": 1000.0,
}


class _ScriptedPlanner(Planner):
    """Minimal, self-contained planner for this demo — intentionally not
    reusing tests/fakes.py (that module isn't on sys.path outside pytest).
    Repeats the last scripted step if the agent asks for more turns than
    the script has, rather than raising.
    """

    def __init__(self, script: list[PlannedToolCall]):
        self._script = script
        self._index = 0

    def next_action(self, context: CaseContext) -> PlannedToolCall:
        call = self._script[min(self._index, len(self._script) - 1)]
        self._index += 1
        return call


class _NullPMClient(PMClient):
    def write_record(self, record: CaseRecord) -> None:
        return None


class _RecordingPhoneClient(PhoneClient):
    """Wraps SimulatedPhoneClient to capture the rich PhoneCheckResult
    (dialogue, not just the flat transcript CaseRecord keeps) for playback,
    without changing any agent.py contract.
    """

    def __init__(self, inner: PhoneClient):
        self._inner = inner
        self.last_result: PhoneCheckResult | None = None

    def verify(self, brief: ModelBrief) -> PhoneCheckResult:
        result = self._inner.verify(brief)
        self.last_result = result
        return result


def _clean_fallback_planner() -> Planner:
    """Equivalent to what OfflinePlanner would choose for an incomplete
    electronic response that is then fully confirmed by phone.
    """
    return _ScriptedPlanner(
        [
            PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
            PlannedToolCall(ToolName.PHONE_INSURER, {}),
            PlannedToolCall(ToolName.SUBMIT_COVERAGE, dict(_CLEAN_SUBMIT_ARGS)),
            PlannedToolCall(ToolName.WRITE_RECORD, {}),
        ]
    )


def _refused_call_planner() -> Planner:
    """The phone call itself fails (representative refuses); the only legal
    move left is to escalate. The code is known in advance here because
    this demo's BREVANTA_INSURANCE_UNSUPPORTED phone fixture is deterministically
    scripted to refuse — a real planner would read the failure code back
    from the phone_insurer tool result instead of having it hardcoded.
    """
    return _ScriptedPlanner(
        [
            PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
            PlannedToolCall(ToolName.PHONE_INSURER, {}),
            PlannedToolCall(ToolName.ESCALATE, {"code": "rep_refused"}),
        ]
    )


def _disagreement_planner() -> Planner:
    """The phone call succeeds and confirms annual_max_remaining=$1,000, but
    the model's submit_coverage claims $1,500 — the guard must lock the case.
    """
    wrong_args = dict(_CLEAN_SUBMIT_ARGS)
    wrong_args["annual_max_remaining"] = 1500.0
    return _ScriptedPlanner(
        [
            PlannedToolCall(ToolName.CHECK_ELIGIBILITY, {}),
            PlannedToolCall(ToolName.PHONE_INSURER, {}),
            PlannedToolCall(ToolName.SUBMIT_COVERAGE, wrong_args),
            PlannedToolCall(ToolName.ESCALATE, {}),
        ]
    )


def _demo_appointment(payer_id: str, appt_id: str, procedure_fee: float = 200.0) -> Appointment:
    return Appointment(
        appt_id=appt_id,
        payer_id=payer_id,
        procedure_codes=["D7140"],
        visit_date=date(2026, 10, 12),
        procedure_fee=procedure_fee,
        patient_name="Synthetic Patient",
        patient_dob=date(1990, 1, 1),
        member_id="SYN-DEMO-0001",
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )


def _slugify(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")


def play_audio_file(path: Path) -> bool:
    """Play one audio file via macOS afplay, blocking until it finishes so
    dialogue turns always play back strictly in order (never overlapping,
    never racing ahead of the printed transcript line).

    Never raises: if afplay isn't available (non-macOS, missing binary) or
    playback fails for any other reason, this returns False and the caller
    falls back to transcript-only. Playback is a presentation nicety; it
    must never crash the demo or affect anything else.
    """
    if sys.platform != "darwin":
        return False
    try:
        subprocess.run(["afplay", str(path)], check=True, capture_output=True)
        return True
    except (OSError, subprocess.CalledProcessError):
        return False


def _play_dialogue(
    result: PhoneCheckResult | None,
    speech: SpeechAdapter,
    audio_dir: Path | None,
    play_audio: bool = False,
) -> None:
    if result is None:
        print("  (no phone call was placed for this case)")
        return
    for turn in result.dialogue:
        voice = voice_for_speaker(turn.speaker)
        label = turn.speaker.value.upper()
        # The transcript line is printed immediately, whether or not this
        # turn has a voice — system-only events (hold time, drops) are
        # always shown and never require synthesized speech.
        print(f"  [{label:<14}] {turn.text}")
        if voice is None:
            continue

        audio = speech.synthesize(turn.text, voice)
        if not audio.ok:
            print(f"                    (audio unavailable: {audio.error})")
            continue
        if audio_dir is None or not audio.audio_bytes:
            continue

        path = audio_dir / f"turn_{turn.turn:02d}_{turn.speaker.value}.mp3"
        path.write_bytes(audio.audio_bytes)
        if not play_audio:
            print(f"                    (audio saved: {path})")
            continue

        # Printed line above already happened "when the audio begins" —
        # play_audio_file blocks, so the next turn's line won't print until
        # this one has finished speaking (sequential, in dialogue order).
        if play_audio_file(path):
            print(f"                    (played: {path})")
        else:
            print(f"                    (playback unavailable — audio saved: {path})")


def _print_call_summary(result: PhoneCheckResult | None) -> None:
    if result is None:
        return
    print()
    print(f"  Call reference number : {result.call_reference_number or '(none captured)'}")
    print(f"  Readback status       : {'confirmed' if result.success else 'failed'}")
    if not result.success:
        print(f"  Phone failure reason  : {result.failure_reason}")


def run_scenario(
    title: str,
    appointment: Appointment,
    planner: Planner,
    speech: SpeechAdapter,
    audio_dir: Path | None,
    store_path: str | None = None,
    play_audio: bool = False,
) -> None:
    print()
    print(BANNER)
    print(f"  SIMULATED INSURER CALL — {title}")
    print("  (No real insurer. No real patient. No real telephony.)")
    print(BANNER)

    phone_client = _RecordingPhoneClient(SimulatedPhoneClient(PHONE_FIXTURES_DIR))
    agent = CaseAgent(
        planner=planner,
        payer_client=FixtureClient(STEDI_FIXTURES_DIR),
        phone_client=phone_client,
        pm_client=_NullPMClient(),
        store=LocalJSONStore(store_path or str(Path.cwd() / ".demo_cases.json")),
    )

    record = agent.run_case(appointment)

    # Each scenario gets its own subdirectory: turn numbering restarts at 1
    # for every call to run_scenario, so scenarios sharing one flat
    # audio_dir would silently overwrite each other's turn_NN_*.mp3 files.
    scenario_audio_dir: Path | None = None
    if audio_dir is not None:
        scenario_audio_dir = audio_dir / _slugify(f"{appointment.appt_id}_{title}")
        scenario_audio_dir.mkdir(parents=True, exist_ok=True)

    _play_dialogue(phone_client.last_result, speech, scenario_audio_dir, play_audio)
    _print_call_summary(phone_client.last_result)

    print()
    print(f"  FINAL CASE OUTCOME    : {record.status.value.upper()}")
    if record.status == CaseStatus.VERIFIED and record.patient_portion is not None:
        print(f"  Patient portion       : ${record.patient_portion.amount}")
        print(f"  Basis                 : {record.patient_portion.basis}")
    if record.status == CaseStatus.FLAGGED and record.escalation is not None:
        print(f"  Escalation reason     : {record.escalation.code}")
        print(f"  Message               : {record.escalation.message}")
        if record.escalation.disputed_fields:
            print(f"  Disputed fields       : {record.escalation.disputed_fields}")
        print("  Checklist for coordinator:")
        for item in record.escalation.checklist:
            print(f"    - {item}")
    print(BANNER)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use real Amazon Polly (us-west-2, neural, MP3) instead of mock audio. "
        "Requires AWS credentials and explicit approval — see CLAUDE.md.",
    )
    parser.add_argument(
        "--no-playback",
        action="store_true",
        help="With --live, generate and save MP3 files but do not play them "
        "(file-generation only). Has no effect without --live, since mock "
        "audio has nothing real to play.",
    )
    return parser


def main() -> None:
    args = _build_arg_parser().parse_args()

    audio_dir: Path | None
    play_audio = False
    if args.live:
        audio_dir = Path.cwd() / "demo_audio"
        audio_dir.mkdir(exist_ok=True)
        speech: SpeechAdapter = PollySpeechAdapter(cache_dir=str(audio_dir / ".cache"))
        play_audio = not args.no_playback
        mode = "live Polly, with playback" if play_audio else "live Polly, files only"
        print(f"Live Polly mode ({mode}): audio will be saved under {audio_dir}")
    else:
        audio_dir = None
        speech = MockSpeechAdapter()
        print("Mock audio mode (default): no AWS calls will be made.")

    run_scenario(
        "successful fallback to phone",
        _demo_appointment("TENVORA_INSURANCE_INCOMPLETE", "DEMO-1"),
        _clean_fallback_planner(),
        speech,
        audio_dir,
        play_audio=play_audio,
    )

    run_scenario(
        "incomplete verification (representative refused)",
        _demo_appointment("BREVANTA_INSURANCE_UNSUPPORTED", "DEMO-2"),
        _refused_call_planner(),
        speech,
        audio_dir,
        play_audio=play_audio,
    )

    run_scenario(
        "insurer/model disagreement",
        _demo_appointment("TENVORA_INSURANCE_INCOMPLETE", "DEMO-3"),
        _disagreement_planner(),
        speech,
        audio_dir,
        play_audio=play_audio,
    )


if __name__ == "__main__":
    main()
