"""Tests for phone.speech — the Amazon Polly adapter and its offline mock.

Every test here injects a fake Polly client (or no client at all); none of
them construct a real boto3 client or touch the network — "Do not
automatically synthesize audio during tests" is satisfied by simply never
doing so, not by a special test-mode flag.
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from coverage_agent.models import ModelBrief
from coverage_agent.phone.dialogue import Speaker
from coverage_agent.phone.simulated_line import SimulatedInsurerLine
from coverage_agent.phone.speech import (
    AGENT_VOICE_ID,
    DEFAULT_ENGINE,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_REGION,
    INSURER_VOICE_ID,
    MAX_SYNTHESIS_CHARS,
    MockSpeechAdapter,
    PollySpeechAdapter,
    SpeechSynthesisError,
    voice_for_speaker,
)
from coverage_agent.phone.verifier import run_phone_check

PHONE_FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "phone")


class FakePollyClient:
    """Stands in for a real boto3 Polly client. Returns canned MP3-shaped
    bytes, or raises per test configuration, and counts calls so caching can
    be proven to avoid duplicate synthesis.
    """

    def __init__(self, raises: Exception | None = None):
        self.raises = raises
        self.calls: list[dict[str, Any]] = []

    def synthesize_speech(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.raises is not None:
            raise self.raises
        return {"AudioStream": io.BytesIO(b"fake-mp3-bytes")}


class TestConstants:
    def test_region_is_us_west_2(self) -> None:
        assert DEFAULT_REGION == "us-west-2"

    def test_engine_is_neural(self) -> None:
        assert DEFAULT_ENGINE == "neural"

    def test_output_format_is_mp3(self) -> None:
        assert DEFAULT_OUTPUT_FORMAT == "mp3"

    def test_default_agent_voice_is_matthew(self) -> None:
        assert AGENT_VOICE_ID == "Matthew"

    def test_default_insurer_voice_is_joanna(self) -> None:
        assert INSURER_VOICE_ID == "Joanna"


class TestVoiceForSpeaker:
    def test_agent_gets_agent_voice(self) -> None:
        assert voice_for_speaker(Speaker.AGENT) == AGENT_VOICE_ID

    def test_representative_gets_insurer_voice(self) -> None:
        assert voice_for_speaker(Speaker.REPRESENTATIVE) == INSURER_VOICE_ID

    def test_system_turns_get_no_voice(self) -> None:
        assert voice_for_speaker(Speaker.SYSTEM) is None


class TestMockSpeechAdapter:
    def test_returns_ok_result_without_calling_aws(self) -> None:
        adapter = MockSpeechAdapter()
        result = adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert result.ok is True
        assert result.content_type == "audio/mpeg"

    def test_tracks_calls(self) -> None:
        adapter = MockSpeechAdapter()
        adapter.synthesize("Hello there.", AGENT_VOICE_ID)
        adapter.synthesize("Goodbye.", INSURER_VOICE_ID)

        assert adapter.calls == [("Hello there.", AGENT_VOICE_ID), ("Goodbye.", INSURER_VOICE_ID)]

    def test_rejects_empty_text(self) -> None:
        adapter = MockSpeechAdapter()
        with pytest.raises(SpeechSynthesisError):
            adapter.synthesize("   ", AGENT_VOICE_ID)

    def test_rejects_oversized_text(self) -> None:
        adapter = MockSpeechAdapter()
        with pytest.raises(SpeechSynthesisError):
            adapter.synthesize("x" * (MAX_SYNTHESIS_CHARS + 1), AGENT_VOICE_ID)


class TestPollySpeechAdapterNeverEagerlyConstructsARealClient:
    def test_constructing_the_adapter_does_not_require_a_client(self) -> None:
        adapter = PollySpeechAdapter(client=None)
        assert adapter._client is None  # noqa: SLF001 - verifying laziness directly


class TestPollySpeechAdapterSuccess:
    def test_synthesizes_and_returns_audio_bytes(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        result = adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert result.ok is True
        assert result.audio_bytes == b"fake-mp3-bytes"
        assert result.cached is False
        assert len(fake.calls) == 1
        assert fake.calls[0]["VoiceId"] == AGENT_VOICE_ID
        assert fake.calls[0]["OutputFormat"] == "mp3"
        assert fake.calls[0]["Engine"] == "neural"

    def test_different_voices_use_different_cache_entries(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        adapter.synthesize("Hello there.", AGENT_VOICE_ID)
        adapter.synthesize("Hello there.", INSURER_VOICE_ID)

        assert len(fake.calls) == 2


class TestPollySpeechAdapterCaching:
    def test_repeated_identical_text_and_voice_is_a_cache_hit(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        first = adapter.synthesize("Hello there.", AGENT_VOICE_ID)
        second = adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert first.cached is False
        assert second.cached is True
        assert second.audio_bytes == first.audio_bytes
        assert len(fake.calls) == 1

    def test_normalization_makes_whitespace_and_case_variants_cache_hits(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        adapter.synthesize("Hello   there.", AGENT_VOICE_ID)
        second = adapter.synthesize("hello there.", AGENT_VOICE_ID)

        assert second.cached is True
        assert len(fake.calls) == 1

    def test_different_engine_is_a_cache_miss(self) -> None:
        fake = FakePollyClient()
        adapter_neural = PollySpeechAdapter(client=fake, engine="neural")
        adapter_standard = PollySpeechAdapter(client=fake, engine="standard")

        adapter_neural.synthesize("Hello there.", AGENT_VOICE_ID)
        adapter_standard.synthesize("Hello there.", AGENT_VOICE_ID)

        assert len(fake.calls) == 2

    def test_different_region_is_a_cache_miss(self) -> None:
        fake = FakePollyClient()
        adapter_west = PollySpeechAdapter(client=fake, region_name="us-west-2")
        adapter_east = PollySpeechAdapter(client=fake, region_name="us-east-1")

        adapter_west.synthesize("Hello there.", AGENT_VOICE_ID)
        adapter_east.synthesize("Hello there.", AGENT_VOICE_ID)

        assert len(fake.calls) == 2

    def test_disk_cache_persists_across_adapter_instances(self, tmp_path: Path) -> None:
        cache_dir = str(tmp_path / "polly-cache")
        fake = FakePollyClient()
        first_adapter = PollySpeechAdapter(client=fake, cache_dir=cache_dir)
        first_adapter.synthesize("Hello there.", AGENT_VOICE_ID)
        assert len(fake.calls) == 1
        assert list(Path(cache_dir).glob("*.mp3"))

        fresh_fake = FakePollyClient()
        second_adapter = PollySpeechAdapter(client=fresh_fake, cache_dir=cache_dir)
        result = second_adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert result.cached is True
        assert result.audio_bytes == b"fake-mp3-bytes"
        assert len(fresh_fake.calls) == 0


class TestPollySpeechAdapterGracefulFailure:
    def test_client_exception_is_returned_not_raised(self) -> None:
        fake = FakePollyClient(raises=RuntimeError("ThrottlingException: Rate exceeded"))
        adapter = PollySpeechAdapter(client=fake)

        result = adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert result.ok is False
        assert result.audio_bytes is None
        assert "ThrottlingException" in (result.error or "")

    def test_failure_is_not_cached(self) -> None:
        fake = FakePollyClient(raises=RuntimeError("timeout"))
        adapter = PollySpeechAdapter(client=fake)

        adapter.synthesize("Hello there.", AGENT_VOICE_ID)
        adapter.synthesize("Hello there.", AGENT_VOICE_ID)

        assert len(fake.calls) == 2  # retried, not served from a bad cache entry


class TestPollySpeechAdapterInputValidation:
    def test_rejects_empty_text_before_calling_aws(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        with pytest.raises(SpeechSynthesisError):
            adapter.synthesize("", AGENT_VOICE_ID)
        assert fake.calls == []

    def test_rejects_oversized_text_before_calling_aws(self) -> None:
        fake = FakePollyClient()
        adapter = PollySpeechAdapter(client=fake)

        with pytest.raises(SpeechSynthesisError):
            adapter.synthesize("x" * (MAX_SYNTHESIS_CHARS + 1), AGENT_VOICE_ID)
        assert fake.calls == []


class TestFailureDoesNotAffectVerification:
    """Polly is presentation only: synthesis failure must never change the
    transcript, the benefit, or the case outcome already produced by
    run_phone_check.
    """

    def test_phone_check_result_unaffected_by_speech_errors(self) -> None:
        brief = ModelBrief(
            appt_id="A1",
            payer_id="TENVORA_INSURANCE_INCOMPLETE",
            procedure_codes=["D7140"],
            visit_date=date(2026, 10, 12),
        )
        result = run_phone_check(brief, SimulatedInsurerLine(PHONE_FIXTURES_DIR))
        assert result.success is True
        original_benefit = result.benefit

        failing_client = FakePollyClient(raises=RuntimeError("boom"))
        adapter = PollySpeechAdapter(client=failing_client)
        for turn in result.dialogue:
            voice = voice_for_speaker(turn.speaker)
            if voice is None:
                continue
            synthesis = adapter.synthesize(turn.text, voice)
            assert synthesis.ok is False  # every synthesis fails...

        # ...yet the already-computed verification result is untouched.
        assert result.success is True
        assert result.benefit is original_benefit


class TestNoPhiReachesSynthesis:
    """Structural proof, not a text-content filter: the dialogue text that
    speech.py ever sees comes only from phone/verifier.py's ModelBrief-driven
    conversation, which never touches patient_name/patient_dob/member_id.
    """

    def test_dialogue_text_never_contains_identity_fields(self) -> None:
        brief = ModelBrief(
            appt_id="A1",
            payer_id="TENVORA_INSURANCE_INCOMPLETE",
            procedure_codes=["D7140"],
            visit_date=date(2026, 10, 12),
        )
        result = run_phone_check(brief, SimulatedInsurerLine(PHONE_FIXTURES_DIR))

        forbidden = ("synthetic patient", "syn-0001", "1990-01-01")
        for turn in result.dialogue:
            lowered = turn.text.lower()
            for marker in forbidden:
                assert marker not in lowered
