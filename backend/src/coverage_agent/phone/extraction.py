"""Turns a representative's spoken/text answer into a typed value for the
read-back loop.

The simulated line's response text (simulated_line.py) is entirely generated
by our own code, so this parser relies on deterministic marker phrases
rather than real NLU. It must still never guess: anything it doesn't
recognize comes back as MISSING, never a fabricated value (CLAUDE.md rule 9).
A real speech-to-text/NLU pipeline (future real telephony) would need a far
more robust parser than this — this one is only as good as the synthetic
text it was built against, and that is an explicit limitation, not a
hidden one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

FIELD_QUESTIONS: dict[str, str] = {
    "active": "Is the plan active for this patient?",
    "covered": "Is the procedure covered under this plan?",
    "deductible_remaining": "What is the remaining deductible?",
    "coinsurance_percent": "What percent of the allowed amount does the plan pay (coinsurance)?",
    "annual_max_remaining": "What is the remaining annual maximum?",
}


class AnswerStatus(StrEnum):
    CONFIRMED = "confirmed"
    AMBIGUOUS = "ambiguous"
    MISSING = "missing"


@dataclass(frozen=True)
class ExtractedAnswer:
    value: bool | Decimal | None
    status: AnswerStatus


_MISSING_MARKERS = (
    "don't have that information",
    "not available in our system",
    "don't have that on file",
)

_AMBIGUOUS_MARKERS = (
    "not entirely sure",
    "not completely certain",
    "i think it might be",
)

# Checked before the positive markers so "inactive"/"not active"/"not covered"
# are never misread via the "active"/"covered" substrings they contain.
_NEGATIVE_MARKERS = ("not active", "inactive", "not covered", "no,")
_POSITIVE_MARKERS = ("is active", "active", "is covered", "covered", "yes")

_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_DOLLAR_RE = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)")


def extract_benefit_value(question: str, rep_response: str) -> ExtractedAnswer:
    """Parse a rep's spoken/text answer for `question` into a typed value.

    `question` is accepted for interface stability and future logging; the
    synthetic response text alone is sufficient to classify it, since this
    module's only caller (verifier.py) always asks one of FIELD_QUESTIONS
    and the simulated line's answers never mix value types in one sentence.
    """
    lowered = rep_response.lower()

    if any(marker in lowered for marker in _MISSING_MARKERS):
        return ExtractedAnswer(value=None, status=AnswerStatus.MISSING)

    if any(marker in lowered for marker in _AMBIGUOUS_MARKERS):
        return ExtractedAnswer(value=None, status=AnswerStatus.AMBIGUOUS)

    percent_match = _PERCENT_RE.search(rep_response)
    if percent_match:
        return ExtractedAnswer(
            value=Decimal(percent_match.group(1)) / Decimal(100), status=AnswerStatus.CONFIRMED
        )

    dollar_match = _DOLLAR_RE.search(rep_response)
    if dollar_match:
        amount = Decimal(dollar_match.group(1).replace(",", ""))
        return ExtractedAnswer(value=amount, status=AnswerStatus.CONFIRMED)

    if any(marker in lowered for marker in _NEGATIVE_MARKERS):
        return ExtractedAnswer(value=False, status=AnswerStatus.CONFIRMED)

    if any(marker in lowered for marker in _POSITIVE_MARKERS):
        return ExtractedAnswer(value=True, status=AnswerStatus.CONFIRMED)

    return ExtractedAnswer(value=None, status=AnswerStatus.MISSING)
