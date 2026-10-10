"""Amazon Polly speech synthesis — presentation only.

This module renders audio for an ALREADY-COMPLETE PhoneCheckResult.dialogue
(verifier.py). It must never run before or during run_phone_check, and
nothing it returns ever feeds back into a coverage value, a verification
decision, or a case's status — synthesis failure here must never change
what the case concluded. If Polly is unavailable, the transcript still
exists and the case still completes/escalates based on the verification
evidence alone (agent.py never even imports this module).

AWS credentials are never hardcoded here: PollySpeechAdapter uses boto3's
default credential resolution (environment, shared config, instance role,
etc.) exactly like every other AWS client in this project.

No real telephony, no real insurer, no real patient data: the only text
this module is ever asked to speak is DialogueTurn.text from the simulated
conversation engine, which is built from ModelBrief + scripted benefit
values — never Appointment.patient_name/patient_dob/member_id. That is a
structural guarantee from how the dialogue is built (phone/verifier.py),
not something this module re-checks by inspecting text content.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from coverage_agent.phone.dialogue import Speaker

DEFAULT_REGION = "us-west-2"
DEFAULT_ENGINE = "neural"
DEFAULT_OUTPUT_FORMAT = "mp3"

AGENT_VOICE_ID = "Matthew"
INSURER_VOICE_ID = "Joanna"

# Amazon Polly's SynthesizeSpeech API caps plain-text input at 3000 billed
# characters for the neural engine. We stay well under that: every
# dialogue turn here is one short sentence, so a much lower cap also
# catches a runaway/garbled turn before it reaches AWS at all.
MAX_SYNTHESIS_CHARS = 1500


def voice_for_speaker(speaker: Speaker) -> str | None:
    """Which Polly voice speaks a given turn. SYSTEM turns (hold time,
    dropped-call notices) are not spoken lines — no voice, no synthesis.
    """
    if speaker == Speaker.AGENT:
        return AGENT_VOICE_ID
    if speaker == Speaker.REPRESENTATIVE:
        return INSURER_VOICE_ID
    return None


class SpeechSynthesisError(Exception):
    """Raised for caller-side problems (empty/oversized text) — distinct
    from an AWS-side failure, which synthesize() reports via
    SynthesizedAudio.error instead of raising, so Polly being unavailable
    never crashes a demo run.
    """


@dataclass
class SynthesizedAudio:
    audio_bytes: bytes | None
    content_type: str
    cached: bool
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.audio_bytes is not None and self.error is None


class SpeechAdapter(ABC):
    @abstractmethod
    def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
        raise NotImplementedError


def _normalize(text: str) -> str:
    return " ".join(text.split()).strip().lower()


def _validate(text: str) -> str:
    normalized = _normalize(text)
    if not normalized:
        raise SpeechSynthesisError("Cannot synthesize empty text")
    if len(normalized) > MAX_SYNTHESIS_CHARS:
        raise SpeechSynthesisError(
            f"Text too long for synthesis: {len(normalized)} chars "
            f"(max {MAX_SYNTHESIS_CHARS})"
        )
    return normalized


class MockSpeechAdapter(SpeechAdapter):
    """Offline/test adapter: never calls AWS, never touches the network.
    This is the default for pytest and for the demo unless real synthesis
    is explicitly requested — "Do not automatically synthesize audio during
    tests" is satisfied by simply never constructing PollySpeechAdapter in
    the test suite, not by any flag on this class.
    """

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
        _validate(text)
        self.calls.append((text, voice_id))
        return SynthesizedAudio(audio_bytes=b"", content_type="audio/mpeg", cached=False)


class PollySpeechAdapter(SpeechAdapter):
    """Real Amazon Polly adapter via boto3.

    The boto3 client is never constructed at import time or in __init__ by
    default — only lazily, on the first real synthesize() call — so simply
    importing this module, or constructing it with an injected fake client
    (as tests do), never requires AWS credentials or network access.
    """

    def __init__(
        self,
        client: Any = None,
        region_name: str = DEFAULT_REGION,
        engine: str = DEFAULT_ENGINE,
        cache_dir: str | None = None,
    ):
        self._client = client
        self.region_name = region_name
        self.engine = engine
        self.cache_dir = cache_dir
        self._memory_cache: dict[tuple[str, str, str, str], bytes] = {}

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("polly", region_name=self.region_name)
        return self._client

    def _cache_key(self, normalized: str, voice_id: str) -> tuple[str, str, str, str]:
        return (normalized, voice_id, self.engine, self.region_name)

    def _disk_path(self, cache_key: tuple[str, str, str, str]) -> Path | None:
        if self.cache_dir is None:
            return None
        digest = hashlib.sha256("|".join(cache_key).encode("utf-8")).hexdigest()
        return Path(self.cache_dir) / f"{digest}.mp3"

    def synthesize(self, text: str, voice_id: str) -> SynthesizedAudio:
        normalized = _validate(text)
        cache_key = self._cache_key(normalized, voice_id)

        if cache_key in self._memory_cache:
            return SynthesizedAudio(
                audio_bytes=self._memory_cache[cache_key], content_type="audio/mpeg", cached=True
            )

        disk_path = self._disk_path(cache_key)
        if disk_path is not None and disk_path.exists():
            audio_bytes = disk_path.read_bytes()
            self._memory_cache[cache_key] = audio_bytes
            return SynthesizedAudio(audio_bytes=audio_bytes, content_type="audio/mpeg", cached=True)

        try:
            client = self._get_client()
            response = client.synthesize_speech(
                Text=text,
                VoiceId=voice_id,
                OutputFormat=DEFAULT_OUTPUT_FORMAT,
                Engine=self.engine,
            )
            audio_bytes = response["AudioStream"].read()
        except Exception as exc:  # noqa: BLE001 - any boto3/botocore failure is "gracefully handled"
            return SynthesizedAudio(
                audio_bytes=None, content_type="audio/mpeg", cached=False, error=str(exc)
            )

        self._memory_cache[cache_key] = audio_bytes
        if disk_path is not None:
            disk_path.parent.mkdir(parents=True, exist_ok=True)
            disk_path.write_bytes(audio_bytes)

        return SynthesizedAudio(audio_bytes=audio_bytes, content_type="audio/mpeg", cached=False)
