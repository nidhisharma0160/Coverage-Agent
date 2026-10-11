"""Smoke tests for scripts/demo_phone_call.py — proves the three demo
scenarios each produce the case outcome the demo claims to show, using the
real demo code (not a reimplementation), in mock-audio mode only.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

import demo_phone_call as demo  # noqa: E402

from coverage_agent.agent import CaseAgent  # noqa: E402
from coverage_agent.models import CaseRecord, CaseStatus, ModelBrief  # noqa: E402
from coverage_agent.payer_client import FixtureClient  # noqa: E402
from coverage_agent.phone.simulated_line import SimulatedInsurerLine  # noqa: E402
from coverage_agent.phone.speech import (  # noqa: E402
    MockSpeechAdapter,
    SpeechAdapter,
    SynthesizedAudio,
    voice_for_speaker,
)
from coverage_agent.phone.verifier import (  # noqa: E402
    PhoneCheckResult,
    SimulatedPhoneClient,
    run_phone_check,
)
from coverage_agent.planner import Planner  # noqa: E402
from coverage_agent.store import LocalJSONStore  # noqa: E402

from .fakes import InMemoryPMClient  # noqa: E402

PHONE_FIXTURES_DIR = demo.PHONE_FIXTURES_DIR


def _run(
    payer_id: str, appt_id: str, planner: Planner, tmp_path: Path
) -> tuple[CaseRecord, demo._RecordingPhoneClient, InMemoryPMClient]:
    phone_client = demo._RecordingPhoneClient(SimulatedPhoneClient(demo.PHONE_FIXTURES_DIR))
    pm_client = InMemoryPMClient()
    agent = CaseAgent(
        planner=planner,
        payer_client=FixtureClient(demo.STEDI_FIXTURES_DIR),
        phone_client=phone_client,
        pm_client=pm_client,
        store=LocalJSONStore(str(tmp_path / "cases.json")),
    )
    record = agent.run_case(demo._demo_appointment(payer_id, appt_id))
    return record, phone_client, pm_client


class TestScenarioOneSuccessfulFallback:
    def test_verifies_with_the_expected_amount(self, tmp_path: Path) -> None:
        record, phone_client, pm_client = _run(
            "TENVORA_INSURANCE_INCOMPLETE", "DEMO-1", demo._clean_fallback_planner(), tmp_path
        )

        assert record.status == CaseStatus.VERIFIED
        assert record.patient_portion is not None
        assert record.patient_portion.amount == pytest.approx(80.0)
        assert record.patient_portion.is_synthetic_estimate is True
        assert phone_client.last_result is not None
        assert phone_client.last_result.success is True
        assert len(pm_client.written) == 1


class TestScenarioTwoIncompleteVerification:
    def test_representative_refusal_escalates(self, tmp_path: Path) -> None:
        record, phone_client, pm_client = _run(
            "BREVANTA_INSURANCE_UNSUPPORTED", "DEMO-2", demo._refused_call_planner(), tmp_path
        )

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "rep_refused"
        assert phone_client.last_result is not None
        assert phone_client.last_result.success is False
        assert pm_client.written == []


class TestScenarioThreeInsurerModelDisagreement:
    def test_locks_and_escalates_without_writing(self, tmp_path: Path) -> None:
        record, phone_client, pm_client = _run(
            "TENVORA_INSURANCE_INCOMPLETE", "DEMO-3", demo._disagreement_planner(), tmp_path
        )

        assert record.status == CaseStatus.FLAGGED
        assert record.escalation is not None
        assert record.escalation.code == "field_mismatch"
        assert record.escalation.disputed_fields == ["annual_max_remaining"]
        assert record.patient_portion is None
        assert phone_client.last_result is not None
        assert phone_client.last_result.success is True  # the call itself succeeded
        assert pm_client.written == []


class TestPlaybackNeverAffectsOutcome:
    def test_mock_speech_adapter_renders_full_dialogue_without_errors(self, tmp_path: Path) -> None:
        _, phone_client, _ = _run(
            "TENVORA_INSURANCE_INCOMPLETE", "DEMO-1", demo._clean_fallback_planner(), tmp_path
        )
        assert phone_client.last_result is not None

        speech = MockSpeechAdapter()
        for turn in phone_client.last_result.dialogue:
            voice = voice_for_speaker(turn.speaker)
            if voice is None:
                continue
            result = speech.synthesize(turn.text, voice)
            assert result.ok is True

    def test_labeled_as_simulated_in_scenario_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        speech = MockSpeechAdapter()
        demo.run_scenario(
            "successful fallback to phone",
            demo._demo_appointment("TENVORA_INSURANCE_INCOMPLETE", "DEMO-LABEL-TEST"),
            demo._clean_fallback_planner(),
            speech,
            None,
            store_path=str(tmp_path / "cases.json"),
        )
        out = capsys.readouterr().out
        assert "SIMULATED INSURER CALL" in out
        assert "no real" in out.lower()


class _AlwaysAudioAdapter(SpeechAdapter):
    """Returns real-looking (non-empty) audio for every turn, unlike
    MockSpeechAdapter's intentionally-empty bytes — needed to exercise the
    playback path, which otherwise has nothing to play.
    """

    def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
        return SynthesizedAudio(
            audio_bytes=b"not-really-mp3", content_type="audio/mpeg", cached=False
        )


class _AlwaysFailingAudioAdapter(SpeechAdapter):
    def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
        return SynthesizedAudio(
            audio_bytes=None, content_type="audio/mpeg", cached=False, error="boom"
        )


def _tenvora_phone_result() -> PhoneCheckResult:
    brief = ModelBrief(
        appt_id="A1",
        payer_id="TENVORA_INSURANCE_INCOMPLETE",
        procedure_codes=["D7140"],
        visit_date=date(2026, 10, 12),
    )
    return run_phone_check(brief, SimulatedInsurerLine(PHONE_FIXTURES_DIR))


class TestPlayAudioFile:
    def test_returns_false_on_non_darwin(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(sys, "platform", "linux")
        assert demo.play_audio_file(tmp_path / "x.mp3") is False

    def test_returns_true_when_afplay_succeeds(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(sys, "platform", "darwin")
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0))
        assert demo.play_audio_file(tmp_path / "x.mp3") is True

    def test_returns_false_when_afplay_binary_missing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(sys, "platform", "darwin")

        def _raise(*a: object, **k: object) -> None:
            raise OSError("afplay not found")

        monkeypatch.setattr(subprocess, "run", _raise)
        assert demo.play_audio_file(tmp_path / "x.mp3") is False

    def test_returns_false_when_afplay_exits_nonzero(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(sys, "platform", "darwin")

        def _raise(*a: object, **k: object) -> None:
            raise subprocess.CalledProcessError(1, ["afplay"])

        monkeypatch.setattr(subprocess, "run", _raise)
        assert demo.play_audio_file(tmp_path / "x.mp3") is False


class TestPlaybackOrdering:
    def test_plays_voiced_turns_in_dialogue_order_only(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        result = _tenvora_phone_result()
        assert result.success is True

        played: list[Path] = []

        def _record_and_succeed(path: Path) -> bool:
            played.append(path)
            return True

        monkeypatch.setattr(demo, "play_audio_file", _record_and_succeed)

        demo._play_dialogue(result, _AlwaysAudioAdapter(), tmp_path, play_audio=True)

        voiced_turns = [t for t in result.dialogue if voice_for_speaker(t.speaker) is not None]
        assert len(played) == len(voiced_turns)
        expected_paths = [
            tmp_path / f"turn_{t.turn:02d}_{t.speaker.value}.mp3" for t in voiced_turns
        ]
        assert played == expected_paths

    def test_system_turns_never_trigger_synthesis_or_playback(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        result = _tenvora_phone_result()
        synthesized: list[str] = []

        class _TrackingAdapter(SpeechAdapter):
            def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
                synthesized.append(text)
                return SynthesizedAudio(audio_bytes=b"x", content_type="audio/mpeg", cached=False)

        monkeypatch.setattr(demo, "play_audio_file", lambda path: True)
        demo._play_dialogue(result, _TrackingAdapter(), tmp_path, play_audio=True)

        system_texts = {t.text for t in result.dialogue if t.speaker.value == "system"}
        assert not (system_texts & set(synthesized))


class TestPlaybackFailureFallsBackToTranscriptOnly:
    def test_playback_failure_does_not_raise_and_notes_fallback(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _tenvora_phone_result()
        monkeypatch.setattr(demo, "play_audio_file", lambda path: False)

        demo._play_dialogue(result, _AlwaysAudioAdapter(), tmp_path, play_audio=True)

        out = capsys.readouterr().out
        assert "playback unavailable" in out
        # the transcript line itself is still shown even though playback failed
        assert "Is the plan active" in out

    def test_synthesis_failure_never_calls_playback_and_keeps_transcript(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _tenvora_phone_result()
        called: list[Path] = []

        def _record_and_succeed(path: Path) -> bool:
            called.append(path)
            return True

        monkeypatch.setattr(demo, "play_audio_file", _record_and_succeed)

        demo._play_dialogue(result, _AlwaysFailingAudioAdapter(), tmp_path, play_audio=True)

        assert called == []
        out = capsys.readouterr().out
        assert "audio unavailable" in out
        assert "Is the plan active" in out  # transcript preserved despite synthesis failure


class TestNoPlaybackIsFileGenerationOnly:
    def test_play_audio_false_writes_files_but_never_plays(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        result = _tenvora_phone_result()
        called: list[Path] = []

        def _record_and_succeed(path: Path) -> bool:
            called.append(path)
            return True

        monkeypatch.setattr(demo, "play_audio_file", _record_and_succeed)

        demo._play_dialogue(result, _AlwaysAudioAdapter(), tmp_path, play_audio=False)

        assert called == []
        assert list(tmp_path.glob("*.mp3"))  # files were still generated


class TestScenarioAudioIsolatedPerSubdirectory:
    """Regression test for the filename-collision fix: turn numbering
    restarts at 1 inside every run_scenario call, so without a per-scenario
    subdirectory, scenario 3's turn_01_agent.mp3 would silently overwrite
    scenario 1's file of the same name under a shared audio_dir.
    """

    def test_three_scenarios_each_get_their_own_subdirectory_with_no_overwrite(
        self, tmp_path: Path
    ) -> None:
        audio_dir = tmp_path / "demo_audio"
        audio_dir.mkdir()
        speech = _AlwaysAudioAdapter()

        scenarios = [
            (
                "successful fallback to phone",
                "TENVORA_INSURANCE_INCOMPLETE",
                "DEMO-1",
                demo._clean_fallback_planner(),
            ),
            (
                "incomplete verification (representative refused)",
                "BREVANTA_INSURANCE_UNSUPPORTED",
                "DEMO-2",
                demo._refused_call_planner(),
            ),
            (
                "insurer/model disagreement",
                "TENVORA_INSURANCE_INCOMPLETE",
                "DEMO-3",
                demo._disagreement_planner(),
            ),
        ]
        for title, payer_id, appt_id, planner in scenarios:
            demo.run_scenario(
                title,
                demo._demo_appointment(payer_id, appt_id),
                planner,
                speech,
                audio_dir,
                store_path=str(tmp_path / "cases.json"),
                play_audio=False,
            )

        subdirs = [p for p in audio_dir.iterdir() if p.is_dir()]
        assert len(subdirs) == 3, f"expected 3 isolated scenario subdirectories, got {subdirs}"

        all_mp3s_by_dir = {d.name: sorted(p.name for p in d.glob("*.mp3")) for d in subdirs}
        # Every subdirectory has its own turn_01_agent.mp3 (or similar) —
        # the collision this test guards against would instead leave only
        # one subdirectory's worth of files total, overwritten in place.
        total_mp3_count = sum(len(files) for files in all_mp3s_by_dir.values())
        assert total_mp3_count > 0
        for files in all_mp3s_by_dir.values():
            assert files, "a scenario subdirectory was created but has no audio files"

    def test_no_playback_run_still_isolates_subdirectories(self, tmp_path: Path) -> None:
        audio_dir = tmp_path / "demo_audio"
        audio_dir.mkdir()
        speech = _AlwaysAudioAdapter()

        demo.run_scenario(
            "scenario a",
            demo._demo_appointment("TENVORA_INSURANCE_INCOMPLETE", "DEMO-A"),
            demo._clean_fallback_planner(),
            speech,
            audio_dir,
            store_path=str(tmp_path / "cases.json"),
        )
        demo.run_scenario(
            "scenario b",
            demo._demo_appointment("TENVORA_INSURANCE_INCOMPLETE", "DEMO-B"),
            demo._clean_fallback_planner(),
            speech,
            audio_dir,
            store_path=str(tmp_path / "cases.json"),
        )

        subdirs = {p.name for p in audio_dir.iterdir() if p.is_dir()}
        assert len(subdirs) == 2
        counts = {d: len(list((audio_dir / d).glob("*.mp3"))) for d in subdirs}
        assert all(count > 0 for count in counts.values()), counts
        # Both scenarios run the identical clean-fallback script, so they
        # should produce the same number of voiced turns — if one
        # subdirectory's files had been silently overwritten by the other,
        # the counts would diverge.
        assert len(set(counts.values())) == 1, counts


class TestArgParser:
    def test_defaults_are_mock_mode_with_playback_irrelevant(self) -> None:
        args = demo._build_arg_parser().parse_args([])
        assert args.live is False
        assert args.no_playback is False

    def test_live_flag(self) -> None:
        args = demo._build_arg_parser().parse_args(["--live"])
        assert args.live is True
        assert args.no_playback is False

    def test_live_with_no_playback(self) -> None:
        args = demo._build_arg_parser().parse_args(["--live", "--no-playback"])
        assert args.live is True
        assert args.no_playback is True
