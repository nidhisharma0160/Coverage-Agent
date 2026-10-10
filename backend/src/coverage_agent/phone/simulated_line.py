"""Deterministic simulated insurer line: scripted answers to the agent's
five benefit questions (phone.extraction.FIELD_QUESTIONS), played out as a
full phone-call conversation — disclosure, hold, ask, read-back/correction,
call reference. Driven entirely by JSON scripts in fixtures/phone/.

This module's output is plain Python/typed state. It has no dependency on
Amazon Polly or any audio concept at all — see phone/speech.py for that
separate, presentation-only layer. Nothing here is a real insurer; every
caller of this module must treat it, and label it, as simulated.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

_DISPOSITIONS = {
    "ok",
    "rep_refused",
    "hold_timeout",
    "ivr_dead_end",
    "dropped_then_recovered",
    "dropped_unrecovered",
}


class CallDroppedError(Exception):
    """Raised by SimulatedInsurerLine when the script says the call drops at
    the current point. Caught by verifier.run_phone_check, which redials
    exactly once (CLAUDE.md rule 8) before giving up.
    """


@dataclass(frozen=True)
class FieldScript:
    """One benefit field's scripted answer.

    value is the ground truth the rep holds (None = genuinely missing).
    misheard_value, if set, is what the agent's (simulated) speech
    transcription perceives on the FIRST pass instead of the true value —
    the read-back step then catches and corrects this, exactly once.
    ambiguous/unresolvable drive the clarifying-question path.
    always_reject_readback simulates a rep who never confirms the read-back
    for this field no matter what is read, to exercise the
    three-failed-rounds escalation independent of mishearing.
    """

    value: bool | Decimal | None
    missing: bool = False
    misheard_value: bool | Decimal | None = None
    ambiguous: bool = False
    unresolvable: bool = False
    always_reject_readback: bool = False


@dataclass(frozen=True)
class CallScript:
    disposition: str
    hold_minutes: int
    call_reference_number: str | None
    limitations_note: str | None
    fields: dict[str, FieldScript]
    drop_at_field: str | None = None


def _parse_value(raw: Any) -> bool | Decimal | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    return Decimal(str(raw))


def load_call_script(fixtures_dir: str, payer_id: str) -> CallScript:
    """Load fixtures/phone/<payer_id>.json. Raises FileNotFoundError if no
    script exists for this payer — a mock patient/payer that falls to the
    phone tier with no script configured is a setup gap, not silently
    treated as any particular outcome (spec section 8).
    """
    path = Path(fixtures_dir) / f"{payer_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"No phone script for payer_id={payer_id!r} at {path}")
    data = json.loads(path.read_text())

    disposition = data["disposition"]
    if disposition not in _DISPOSITIONS:
        raise ValueError(f"Unknown call script disposition: {disposition!r}")

    fields: dict[str, FieldScript] = {}
    for name, raw_entry in data.get("fields", {}).items():
        fields[name] = FieldScript(
            value=_parse_value(raw_entry.get("value")),
            missing=bool(raw_entry.get("missing", False)),
            misheard_value=_parse_value(raw_entry.get("misheard_value")),
            ambiguous=bool(raw_entry.get("ambiguous", False)),
            unresolvable=bool(raw_entry.get("unresolvable", False)),
            always_reject_readback=bool(raw_entry.get("always_reject_readback", False)),
        )

    return CallScript(
        disposition=disposition,
        hold_minutes=int(data.get("hold_minutes", 0)),
        call_reference_number=data.get("call_reference_number"),
        limitations_note=data.get("limitations_note"),
        fields=fields,
        drop_at_field=data.get("drop_at_field"),
    )


def format_spoken_value(field: str, value: bool | Decimal) -> str:
    """Render a value the way the agent would say it out loud when reading
    it back. Shared by SimulatedInsurerLine (to know what "correct" sounds
    like) and verifier.run_phone_check (to build the read-back prompt) so
    the two always agree on formatting without duplicating it.
    """
    if field in ("active", "covered"):
        return "yes" if value else "no"
    if field == "coinsurance_percent":
        assert isinstance(value, Decimal)
        return f"{value * 100:.0f} percent"
    assert isinstance(value, Decimal)
    return f"${value:.2f}"


def _confirmed_text(field: str, value: bool | Decimal, corrected: bool = False) -> str:
    prefix = "Let me correct that — " if corrected else ""
    if field == "active":
        return prefix + ("Yes, the plan is active." if value else "No, the plan is not active.")
    if field == "covered":
        return prefix + (
            "Yes, the procedure is covered." if value else "No, that procedure is not covered."
        )
    assert isinstance(value, Decimal)
    if field == "coinsurance_percent":
        return prefix + f"The plan pays {value * 100:.0f}% for this procedure."
    if field == "deductible_remaining":
        return prefix + f"The remaining deductible is ${value:.2f}."
    if field == "annual_max_remaining":
        return prefix + f"The remaining annual maximum is ${value:.2f}."
    raise ValueError(f"Unknown field: {field}")


def _missing_text(field: str) -> str:
    return "I don't have that information available in our system."


def _ambiguous_text(unresolvable: bool) -> str:
    if unresolvable:
        return "I'm still not completely certain, I'm sorry."
    return "I'm not entirely sure, let me check on that for you."


class InsurerLine(ABC):
    """Interface both SimulatedInsurerLine and (eventually) ConnectLine
    implement, so phone/verifier.py is telephony-implementation-agnostic.
    """

    @abstractmethod
    def dial(self, payer_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def navigate_menu(self) -> bool:
        """Return True once a representative is reached, False on a dead end."""
        raise NotImplementedError

    @abstractmethod
    def wait_on_hold(self) -> int:
        """Return minutes waited on hold."""
        raise NotImplementedError

    @abstractmethod
    def disclose_automated_assistant(self) -> bool:
        """Return True if the rep allows the call to continue."""
        raise NotImplementedError

    @abstractmethod
    def ask_question(self, field: str, question_text: str) -> str:
        """Return the representative's raw spoken/text answer."""
        raise NotImplementedError

    @abstractmethod
    def read_back(self, field: str, spoken_value: str) -> bool:
        """Return True if the rep confirms the read-back value as correct."""
        raise NotImplementedError

    @abstractmethod
    def get_call_reference_number(self) -> str | None:
        raise NotImplementedError


class SimulatedInsurerLine(InsurerLine):
    """Loads a scripted call from fixtures/phone/<payer_id>.json and plays
    it back deterministically. Never a real insurer — every demo/UI
    surfacing this must say so (spec rules; see verifier.py).
    """

    def __init__(self, fixtures_dir: str):
        self.fixtures_dir = fixtures_dir
        self._script: CallScript | None = None
        self._attempt = 0
        self._corrected: set[str] = set()
        self._clarified: set[str] = set()

    @property
    def script(self) -> CallScript:
        if self._script is None:
            raise RuntimeError("dial() must be called before using the line")
        return self._script

    def dial(self, payer_id: str) -> None:
        self._attempt += 1
        if self._script is None:
            self._script = load_call_script(self.fixtures_dir, payer_id)
        self._corrected = set()
        self._clarified = set()

    def _drops_now(self, field: str) -> bool:
        script = self.script
        if script.drop_at_field != field:
            return False
        if script.disposition == "dropped_then_recovered":
            return self._attempt == 1
        if script.disposition == "dropped_unrecovered":
            return True
        return False

    def navigate_menu(self) -> bool:
        return self.script.disposition != "ivr_dead_end"

    def wait_on_hold(self) -> int:
        return self.script.hold_minutes

    def disclose_automated_assistant(self) -> bool:
        return self.script.disposition != "rep_refused"

    def ask_question(self, field: str, question_text: str) -> str:
        if self._drops_now(field):
            raise CallDroppedError(f"Call dropped while asking about {field}")

        fs = self.script.fields.get(field)
        if fs is None or fs.missing:
            return _missing_text(field)

        if fs.ambiguous and field not in self._clarified:
            self._clarified.add(field)
            return _ambiguous_text(unresolvable=False)
        if fs.ambiguous and field in self._clarified:
            if fs.unresolvable:
                return _ambiguous_text(unresolvable=True)
            assert fs.value is not None
            return _confirmed_text(field, fs.value)

        if fs.misheard_value is not None and field not in self._corrected:
            return _confirmed_text(field, fs.misheard_value)

        assert fs.value is not None
        return _confirmed_text(field, fs.value, corrected=field in self._corrected)

    def read_back(self, field: str, spoken_value: str) -> bool:
        fs = self.script.fields.get(field)
        if fs is None or fs.value is None:
            return False
        if fs.always_reject_readback:
            self._corrected.add(field)
            return False
        expected = format_spoken_value(field, fs.value)
        if spoken_value == expected:
            return True
        self._corrected.add(field)
        return False

    def get_call_reference_number(self) -> str | None:
        return self.script.call_reference_number

    @property
    def limitations_note(self) -> str | None:
        return self.script.limitations_note
