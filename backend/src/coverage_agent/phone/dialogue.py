"""The structured dialogue model: what was said, by whom, in what order,
and which benefit field (if any) each turn substantiates.

This is deliberately separate from the Polly speech layer (speech.py) and
from the authoritative benefit data (AuthoritativeBenefit): a DialogueTurn is
presentation/audit material only. The value that ends up on
AuthoritativeBenefit always comes from the conversation engine's own typed
state (verifier.py), never by re-parsing a DialogueTurn's text — see
verifier.py's module docstring for why that separation matters.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class Speaker(StrEnum):
    """Who is "talking" in a given turn. SYSTEM is a non-speech event (hold
    time elapsed, call dropped, redialing) — present in the transcript for
    audit completeness, but speech.py never synthesizes audio for it.
    """

    AGENT = "agent"
    REPRESENTATIVE = "representative"
    SYSTEM = "system"


class DialogueTurn(BaseModel):
    """One line of the call transcript.

    evidence_ref names the AuthoritativeBenefit field this turn provides or
    confirms evidence for (e.g. "deductible_remaining"), or None for turns
    that carry no benefit evidence (disclosure, hold, closing, limitations
    commentary, system events).
    """

    turn: int
    speaker: Speaker
    text: str
    evidence_ref: str | None = None


def format_transcript_line(turn: DialogueTurn) -> str:
    """Flatten one turn to the "SPEAKER: text" string shape already used by
    PhoneCheckResult.transcript / CaseRecord.transcript (spec section 8's
    audit trace), so existing consumers need no changes.
    """
    return f"{turn.speaker.value.upper()}: {turn.text}"
