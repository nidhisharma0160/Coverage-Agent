"""Phone verifier state machine: dial, menu, hold, disclose, ask five
questions, read back every number, collect a call reference number.
Enforces CLAUDE.md rules 5, 7, 8 (phone sequencing, read-back, hold/redial
limits).

Separation of concerns, deliberately: this module produces a
PhoneCheckResult from typed conversation state (an AuthoritativeBenefit, a
call reference, a structured DialogueTurn list). It has no dependency on
Amazon Polly — phone/speech.py renders audio from an ALREADY-COMPLETE
PhoneCheckResult.dialogue afterward, strictly for presentation, and can
never feed anything back into the value on AuthoritativeBenefit or into
whether the call succeeded. If you are tempted to let a speech-layer
concern influence run_phone_check, don't — that violates the "Polly is
presentation only" rule this module exists to protect.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from coverage_agent.models import AuthoritativeBenefit, ModelBrief
from coverage_agent.phone.dialogue import DialogueTurn, Speaker, format_transcript_line
from coverage_agent.phone.extraction import FIELD_QUESTIONS, AnswerStatus, extract_benefit_value
from coverage_agent.phone.simulated_line import (
    CallDroppedError,
    InsurerLine,
    SimulatedInsurerLine,
    format_spoken_value,
)

MAX_HOLD_MINUTES = 45
MAX_READBACK_ROUNDS = 3
MAX_REDIALS = 1


class PhoneCheckResult:
    def __init__(
        self,
        success: bool,
        benefit: AuthoritativeBenefit | None,
        call_reference_number: str | None,
        transcript: list[str],
        failure_reason: str | None = None,
        dialogue: list[DialogueTurn] | None = None,
    ):
        self.success = success
        self.benefit = benefit
        self.call_reference_number = call_reference_number
        self.transcript = transcript
        self.failure_reason = failure_reason
        self.dialogue = dialogue if dialogue is not None else []


class PhoneClient(ABC):
    """What agent.py depends on for the phone_insurer tool: one phone
    verification attempt per call, given only the model's brief. Concrete
    implementations wrap run_phone_check against a real InsurerLine (Phase 2);
    tests use a canned test double instead (tests/fakes.py) when exercising
    agent.py's guard logic in isolation from phone mechanics.
    """

    @abstractmethod
    def verify(self, brief: ModelBrief) -> PhoneCheckResult:
        raise NotImplementedError


class _CallTranscript:
    """Accumulates DialogueTurns in order during one run_phone_check call."""

    def __init__(self) -> None:
        self.turns: list[DialogueTurn] = []

    def add(self, speaker: Speaker, text: str, evidence_ref: str | None = None) -> None:
        self.turns.append(
            DialogueTurn(
                turn=len(self.turns) + 1, speaker=speaker, text=text, evidence_ref=evidence_ref
            )
        )

    def as_strings(self) -> list[str]:
        return [format_transcript_line(t) for t in self.turns]


def _fail(transcript: _CallTranscript, reason: str) -> PhoneCheckResult:
    return PhoneCheckResult(
        success=False,
        benefit=None,
        call_reference_number=None,
        transcript=transcript.as_strings(),
        failure_reason=reason,
        dialogue=transcript.turns,
    )


def run_phone_check(brief: ModelBrief, line: InsurerLine) -> PhoneCheckResult:
    """Execute one phone verification attempt end-to-end against the given
    InsurerLine implementation (simulated or, later, real), redialing at
    most once on a dropped call.
    """
    transcript = _CallTranscript()
    redials_used = 0

    while True:
        try:
            return _attempt_call(brief, line, transcript)
        except CallDroppedError:
            transcript.add(Speaker.SYSTEM, "Call dropped.")
            if redials_used >= MAX_REDIALS:
                return _fail(transcript, "call_dropped_unrecovered")
            redials_used += 1
            transcript.add(Speaker.SYSTEM, "Redialing...")


def _attempt_call(
    brief: ModelBrief, line: InsurerLine, transcript: _CallTranscript
) -> PhoneCheckResult:
    line.dial(brief.payer_id)
    transcript.add(
        Speaker.SYSTEM, f"Dialing {brief.payer_id} to verify benefits for appointment "
        f"{brief.appt_id}."
    )

    reached = line.navigate_menu()
    if not reached:
        return _fail(transcript, "ivr_dead_end")

    hold_minutes = line.wait_on_hold()
    transcript.add(Speaker.SYSTEM, f"On hold for {hold_minutes} minutes.")
    if hold_minutes > MAX_HOLD_MINUTES:
        return _fail(transcript, "hold_timeout")

    transcript.add(
        Speaker.AGENT,
        "Hello, this is an automated assistant calling to verify benefits. "
        "This call may be recorded for quality and accuracy.",
    )
    allowed = line.disclose_automated_assistant()
    transcript.add(
        Speaker.REPRESENTATIVE,
        "Yes, go ahead." if allowed else (
            "I'm not comfortable speaking with an automated system. "
            "Please have someone call back."
        ),
    )
    if not allowed:
        return _fail(transcript, "rep_refused")

    resolved: dict[str, object] = {}
    for field, question_text in FIELD_QUESTIONS.items():
        value = _resolve_field(field, question_text, line, transcript)
        if value is _UNRESOLVED:
            return _fail(transcript, "unclear_answer")
        resolved[field] = None if value is _MISSING else value

    _ask_limitations(line, transcript)

    reference = line.get_call_reference_number()
    transcript.add(Speaker.AGENT, "Could I get a reference number for this call?")
    transcript.add(
        Speaker.REPRESENTATIVE,
        f"Yes, it's {reference}." if reference else "I'm sorry, I don't have one to give you.",
    )
    transcript.add(Speaker.AGENT, "Thank you for your time. Goodbye.")

    benefit = AuthoritativeBenefit(**resolved, source="phone_readback")  # type: ignore[arg-type]
    return PhoneCheckResult(
        success=True,
        benefit=benefit,
        call_reference_number=reference,
        transcript=transcript.as_strings(),
        dialogue=transcript.turns,
    )


class _Sentinel:
    def __repr__(self) -> str:  # pragma: no cover - debugging aid only
        return "<unresolved>"


_UNRESOLVED = _Sentinel()
_MISSING = _Sentinel()


def _resolve_field(
    field: str, question_text: str, line: InsurerLine, transcript: _CallTranscript
) -> object:
    """Ask, clarify-if-ambiguous, then read-back-confirm one benefit field.
    Returns the confirmed value, _MISSING (genuinely absent, never
    fabricated), or _UNRESOLVED (the whole call must fail).
    """
    transcript.add(Speaker.AGENT, question_text, evidence_ref=field)
    raw = line.ask_question(field, question_text)
    transcript.add(Speaker.REPRESENTATIVE, raw, evidence_ref=field)
    extracted = extract_benefit_value(question_text, raw)

    if extracted.status == AnswerStatus.MISSING:
        return _MISSING

    if extracted.status == AnswerStatus.AMBIGUOUS:
        clarify_text = f"Could you clarify the answer on {field.replace('_', ' ')}?"
        transcript.add(Speaker.AGENT, clarify_text, evidence_ref=field)
        raw = line.ask_question(field, clarify_text)
        transcript.add(Speaker.REPRESENTATIVE, raw, evidence_ref=field)
        extracted = extract_benefit_value(clarify_text, raw)
        if extracted.status != AnswerStatus.CONFIRMED:
            return _UNRESOLVED

    value = extracted.value
    assert value is not None
    for round_number in range(MAX_READBACK_ROUNDS):
        spoken = format_spoken_value(field, value)
        transcript.add(
            Speaker.AGENT, f"To confirm, {_readback_phrase(field, spoken)}. Is that correct?",
            evidence_ref=field,
        )
        confirmed = line.read_back(field, spoken)
        if confirmed:
            transcript.add(Speaker.REPRESENTATIVE, "Yes, that's correct.", evidence_ref=field)
            return value

        transcript.add(Speaker.REPRESENTATIVE, "No, that's not right.", evidence_ref=field)
        if round_number == MAX_READBACK_ROUNDS - 1:
            break
        raw = line.ask_question(field, f"Could you restate the correct {field.replace('_', ' ')}?")
        transcript.add(Speaker.REPRESENTATIVE, raw, evidence_ref=field)
        retried = extract_benefit_value(question_text, raw)
        if retried.status != AnswerStatus.CONFIRMED:
            return _UNRESOLVED
        value = retried.value
        assert value is not None

    return _UNRESOLVED


def _readback_phrase(field: str, spoken: str) -> str:
    if field in ("active", "covered"):
        label = "the plan is active" if field == "active" else "the procedure is covered"
        return f"{label}" if spoken == "yes" else f"{label.replace('is', 'is not')}"
    label = field.replace("_", " ")
    return f"{label} is {spoken}"


def _ask_limitations(line: InsurerLine, transcript: _CallTranscript) -> None:
    note = getattr(line, "limitations_note", None)
    transcript.add(Speaker.AGENT, "Are there any limitations I should be aware of?")
    transcript.add(
        Speaker.REPRESENTATIVE, note or "No limitations apply to this procedure."
    )


class SimulatedPhoneClient(PhoneClient):
    """The real (non-fake) PhoneClient implementation for offline/demo runs:
    builds a fresh SimulatedInsurerLine per call and drives it through
    run_phone_check. This is what agent.py uses outside of tests; tests of
    agent.py's guard logic use tests/fakes.py's FakePhoneClient instead, to
    keep guard tests independent of phone-mechanics correctness.
    """

    def __init__(self, fixtures_dir: str):
        self.fixtures_dir = fixtures_dir

    def verify(self, brief: ModelBrief) -> PhoneCheckResult:
        line = SimulatedInsurerLine(self.fixtures_dir)
        return run_phone_check(brief, line)
