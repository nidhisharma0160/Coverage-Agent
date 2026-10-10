"""Builds the coordinator's plain-language reason + checklist for an
escalation (spec section 11 / FR-20). Every entry below maps one escalation
code to a message and a checklist scoped to only what's actually unresolved —
never a generic "call the insurer" note, and never pulling in fields the
model and payer already agreed on.
"""

from __future__ import annotations

from coverage_agent.models import EscalationReason
from coverage_agent.phone.extraction import FIELD_QUESTIONS

_FIELD_LABELS = {
    "active": "whether the plan is active",
    "covered": "whether this procedure is covered",
    "coinsurance_percent": "the coinsurance / plan-paid percentage",
    "deductible_remaining": "the remaining deductible",
    "annual_max_remaining": "the remaining annual maximum",
    "copay": "the copay",
    "out_of_pocket_max_remaining": "the remaining out-of-pocket maximum",
}

# Single source of truth for the agent's five benefit questions lives in
# phone.extraction (the module that also has to parse answers to them);
# followup.py reuses it so a "call manually" checklist never drifts from
# what the agent actually asks on a call.
_FIVE_BENEFIT_QUESTIONS = list(FIELD_QUESTIONS.values())


def _field_label(field: str) -> str:
    return _FIELD_LABELS.get(field, field)


def _string_list(context: dict[str, object], key: str) -> list[str]:
    value = context.get(key, [])
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def build_checklist(code: str, context: dict[str, object]) -> EscalationReason:
    """Map an escalation code to a plain-language message and a checklist.

    Unrecognized codes fall back to a generic-but-non-empty checklist rather
    than raising — an escalation must never itself fail (CLAUDE.md rule 10).
    """
    if code == "turn_limit_exceeded":
        return EscalationReason(
            code=code,
            message="The agent could not finish this case within its turn limit.",
            checklist=[
                "Review the case trace to see where the agent stalled.",
                "Verify eligibility and benefits manually.",
            ],
        )

    if code == "planner_error":
        return EscalationReason(
            code=code,
            message="The planner failed while working this case.",
            checklist=[
                "Review the case trace for the error.",
                "Verify eligibility and benefits manually.",
            ],
        )

    if code == "rejected_member":
        return EscalationReason(
            code=code,
            message="The payer rejected the subscriber lookup.",
            checklist=[
                "Confirm the member ID on file.",
                "Confirm the patient's date of birth on file.",
                "Confirm the payer selected is correct.",
            ],
        )

    if code == "field_mismatch":
        disputed = _string_list(context, "disputed_fields")
        checklist = [
            f"Confirm {_field_label(field)} directly with the payer."
            for field in disputed
        ] or ["Confirm the disputed benefit value directly with the payer."]
        raw_mismatches = context.get("mismatches", [])
        mismatches = raw_mismatches if isinstance(raw_mismatches, list) else []
        return EscalationReason(
            code=code,
            message=(
                "The model's reading of coverage did not match the payer's data. "
                "No estimate was written."
            ),
            checklist=checklist,
            disputed_fields=disputed,
            mismatches=mismatches,
        )

    if code == "incomplete_benefit_data":
        missing = _string_list(context, "missing_fields")
        checklist = [
            f"Obtain {_field_label(field)} from the payer." for field in missing
        ] or ["Obtain the missing benefit information from the payer."]
        return EscalationReason(
            code=code,
            message=(
                "The payer's response was missing information needed to "
                "calculate the estimate."
            ),
            checklist=checklist,
            disputed_fields=missing,
        )

    if code == "missing_verified_allowed_amount":
        return EscalationReason(
            code=code,
            message=(
                "This is a real-source case with no independently verified "
                "payer-allowed amount. The synthetic demo assumption (billed "
                "fee = allowed amount) does not apply here, so no "
                "patient-responsibility estimate was calculated or written."
            ),
            checklist=[
                "Obtain the payer's actual contracted/allowed amount for this "
                "procedure before estimating the patient's portion.",
            ],
        )

    if code == "coverage_inactive":
        return EscalationReason(
            code=code,
            message="Coverage is not active for this patient.",
            checklist=[
                "Ask the patient for updated insurance information.",
                "If no active coverage is found, prepare a self-pay estimate.",
            ],
        )

    if code == "non_covered":
        return EscalationReason(
            code=code,
            message="This procedure is excluded from the patient's dental plan.",
            checklist=[
                "Check whether a medical plan may cover this procedure instead.",
                "If not, prepare a self-pay estimate.",
            ],
        )

    if code == "hold_timeout":
        return EscalationReason(
            code=code,
            message="The hold exceeded 45 minutes. Call back later.",
            checklist=["Retry the call at a lower-volume time."],
        )

    if code == "rep_refused":
        return EscalationReason(
            code=code,
            message=(
                "The representative would not continue with an automated "
                "caller. Call manually."
            ),
            checklist=list(_FIVE_BENEFIT_QUESTIONS),
        )

    if code == "ivr_dead_end":
        return EscalationReason(
            code=code,
            message="The phone menu reached a dead end. Call manually.",
            checklist=list(_FIVE_BENEFIT_QUESTIONS),
        )

    if code == "call_dropped_unrecovered":
        return EscalationReason(
            code=code,
            message="The call dropped and could not be recovered after one redial.",
            checklist=["Call back and complete the benefit check manually."],
        )

    if code == "unclear_answer":
        return EscalationReason(
            code=code,
            message="The representative's answer remained unclear after a repeat.",
            checklist=["Call back for a clearer answer on the unresolved benefit."],
        )

    if code == "pm_system_down":
        return EscalationReason(
            code=code,
            message=(
                "The practice-management system was unavailable. The verified "
                "record was retained — enter manually."
            ),
            checklist=[
                "Enter the already-verified benefit values manually once the system is back."
            ],
        )

    note = context.get("note")
    return EscalationReason(
        code=code,
        message=f"Unrecognized escalation reason: {code}." + (f" Note: {note}" if note else ""),
        checklist=["Review this case manually; it did not match a known escalation reason."],
    )
