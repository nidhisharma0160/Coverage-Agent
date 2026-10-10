"""Data contracts shared across coverage_agent modules.

These are pure data shapes (Pydantic models / enums) with no business logic.
Business rules that operate on these types live in calculator.py, validator.py,
and agent.py — not here.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class PlanType(StrEnum):
    """Which insurance plan type a case is routed to checking (spec section 6)."""

    DENTAL = "dental"
    MEDICAL = "medical"


class ToolName(StrEnum):
    """The fixed set of tools the planner may choose among (spec section 8)."""

    CHECK_ELIGIBILITY = "check_eligibility"
    PHONE_INSURER = "phone_insurer"
    SUBMIT_COVERAGE = "submit_coverage"
    WRITE_RECORD = "write_record"
    ESCALATE = "escalate"


class EligibilityOutcome(StrEnum):
    """Classification of a check_eligibility result (spec section 8).

    AUTH_FAILURE, RATE_LIMITED, and TIMEOUT were added in Phase 3 to let
    StediEligibilityClient distinguish our own transport-level failures
    (bad API key, throttled, no response in time) from TRANSIENT (generic
    retriable payer-side issue) and from REJECTED (the payer looked up the
    subscriber and definitively could not find/validate them). None of
    these three block phone fallback the way REJECTED does (agent.py's
    guard only checks for REJECTED) — a failure to even complete the
    electronic check is exactly the case phone fallback exists for.
    """

    OK = "ok"
    TRANSIENT = "transient"
    GARBAGE = "garbage"
    UNSUPPORTED = "unsupported"
    REJECTED = "rejected"
    AUTH_FAILURE = "auth_failure"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"


class CaseStatus(StrEnum):
    """Terminal status of a case record."""

    VERIFIED = "verified"
    FLAGGED = "flagged"
    IN_PROGRESS = "in_progress"


class DataSourceType(StrEnum):
    """Machine-enforced classification of where a case's data originated.

    Set exactly once, at case intake, on the Appointment itself — never
    inferred from a payer name, a fixture filename, or a comment, and never
    touchable by the model (it is not part of ModelBrief, and no tool
    argument the model can supply feeds into it). calculator.py and agent.py
    use this to gate which patient-portion calculation path is legal for a
    case: only SYNTHETIC_DEMO cases may use calculator.synthetic_allowed_amount.
    """

    SYNTHETIC_DEMO = "synthetic_demo"
    REAL_SOURCE = "real_source"


class Appointment(BaseModel):
    """A single upcoming case to verify. Identifying fields (name/DOB/member_id)
    are resolved by tools and must never be forwarded into a model-facing brief.

    procedure_fee is the practice's own fee-schedule amount for the procedure.
    Sourcing it from a real fee schedule is out of scope for this build; it is
    treated as a known input on the synthetic appointment data.

    data_source has no default — every appointment must be explicitly
    classified at construction time (see DataSourceType).
    """

    model_config = ConfigDict(frozen=True)

    appt_id: str
    payer_id: str
    procedure_codes: list[str]
    visit_date: date
    procedure_fee: float
    patient_name: str
    patient_dob: date
    member_id: str
    data_source: DataSourceType


class ModelBrief(BaseModel):
    """The only appointment data the planner/model is allowed to see.

    Deliberately excludes patient_name, patient_dob, and member_id (spec rule 8
    / CLAUDE.md security constraints). Also excludes procedure_fee: the model
    never does dollar math, so it has no need for the fee amount either.
    """

    model_config = ConfigDict(frozen=True)

    appt_id: str
    payer_id: str
    procedure_codes: list[str]
    visit_date: date

    @classmethod
    def from_appointment(cls, appointment: Appointment) -> ModelBrief:
        return cls(
            appt_id=appointment.appt_id,
            payer_id=appointment.payer_id,
            procedure_codes=appointment.procedure_codes,
            visit_date=appointment.visit_date,
        )


class AuthoritativeBenefit(BaseModel):
    """Benefit fields pulled from a payer-authoritative source: a raw Stedi 271
    field set, or rep-confirmed values read back on a phone call.

    All dollar/ratio fields are Decimal, never float — see calculator.py for
    why (deterministic cent rounding; float binary artifacts are not
    acceptable for a patient-facing dollar estimate).

    coinsurance_percent is the fraction of the allowed amount the PLAN pays
    (e.g. 0.8 for "plan pays 80%"), matching how a rep states it and how Stedi's
    benefitPercent is read (spec rule 7: "Reps usually state the percent the
    plan pays"). calculator.py derives the patient's coinsurance share as
    1 - coinsurance_percent; it is never stored pre-flipped here, so this type
    stays a literal mirror of what the source said.

    covered is True only when procedure-applicable, authoritative evidence
    affirmatively confirms coverage for the specific procedure billed (e.g. an
    active line carrying a matching procedure code), and False only when
    procedure-applicable evidence affirmatively confirms exclusion (a Stedi
    `I` line naming the matching procedure code). It defaults to, and must be
    allowed to remain, None (unknown) — the mere ABSENCE of an exclusion code
    is not evidence of coverage, and an exclusion code with no procedure
    qualifier (or a qualifier that does not match) is not evidence either way.
    Downstream code (calculator.py) must treat covered=None as an escalation
    trigger, never as a stand-in for True or False.

    verified_allowed_amount is the payer-contracted price for the procedure,
    independently obtained from an authoritative source — NOT the practice's
    billed fee (see calculator.py's module docstring on that distinction).
    Nothing in this codebase currently sets this (Phase 1 has no contracted
    fee schedule or claim-adjudication integration); it exists so a
    REAL_SOURCE case has a well-defined place to carry one if/when a future
    integration supplies it, and so its absence can be checked explicitly
    rather than improvised at the call site.
    """

    active: bool | None = None
    covered: bool | None = None
    coinsurance_percent: Decimal | None = None
    deductible_remaining: Decimal | None = None
    annual_max_remaining: Decimal | None = None
    copay: Decimal | None = None
    out_of_pocket_max_remaining: Decimal | None = None
    verified_allowed_amount: Decimal | None = None
    source: str  # e.g. "stedi_271" or "phone_readback"


class BenefitReading(BaseModel):
    """The model's claim about a case's benefits, submitted via submit_coverage.

    Structurally identical to AuthoritativeBenefit (minus `source`) on purpose:
    validator.py compares the two field by field. This type must never carry a
    computed patient-responsibility dollar amount — that is calculator.py's job
    alone.

    extra="forbid": this is the one model-facing data contract the model's
    tool-call arguments populate directly, so any unexpected key (an amount,
    a smuggled classification flag, a typo) must raise ValidationError rather
    than being silently dropped. agent._submit_coverage already catches
    ValidationError and converts it into a GuardRejection — tightening this
    is a drop-in strengthening of an existing guard, not a new mechanism.
    """

    model_config = ConfigDict(extra="forbid")

    active: bool | None = None
    covered: bool | None = None
    coinsurance_percent: Decimal | None = None
    deductible_remaining: Decimal | None = None
    annual_max_remaining: Decimal | None = None
    copay: Decimal | None = None
    out_of_pocket_max_remaining: Decimal | None = None


class FieldMismatch(BaseModel):
    field: str
    payer_value: Decimal | bool | None
    model_value: Decimal | bool | None


class ValidationResult(BaseModel):
    accepted: bool
    mismatches: list[FieldMismatch] = []


class PatientPortion(BaseModel):
    """Output of calculator.py. Never constructed from model-provided numbers.

    is_synthetic_estimate is a structured, machine-readable flag — not just a
    note buried in `basis` text — so any consumer (CLI, future API, future
    UI) can detect and visibly label a synthetic demo estimate without
    parsing free text. True whenever the allowed_amount behind this estimate
    came from calculator.synthetic_allowed_amount() rather than an
    independently verified source.
    """

    plan_type: PlanType
    amount: Decimal
    is_synthetic_estimate: bool
    basis: str  # human-readable explanation of the computation
    # Structured breakdown of the same computation `basis` already
    # describes in prose — added (Phase 5B.1) so a dashboard can render
    # readable rows without parsing that prose as financial data. Set by
    # calculator.py alongside `amount`/`basis`; no new math, no new
    # financial rule — these are intermediate values the calculation
    # already produces internally.
    allowed_amount: Decimal | None = None
    deductible_applied: Decimal | None = None
    patient_coinsurance_share: Decimal | None = None


class EscalationReason(BaseModel):
    code: str
    message: str
    checklist: list[str]
    disputed_fields: list[str] = []
    # Structured payer-vs-model values for a field_mismatch escalation —
    # added (Phase 5B.1) so a dashboard can show the actual disputed
    # values without parsing them out of trace[].outcome_summary's prose.
    # Empty for every other escalation code.
    mismatches: list[FieldMismatch] = []


class ToolCallRecord(BaseModel):
    """One entry in a case's audit trace."""

    tool: ToolName
    turn: int
    outcome_summary: str
    timestamp: datetime


class CaseRecord(BaseModel):
    appt_id: str
    status: CaseStatus
    data_source: DataSourceType | None = None
    plan_type: PlanType | None = None
    # payer_id/procedure_codes mirror the exact same fields already on
    # ModelBrief — not PHI, just case-routing metadata — added so a
    # read-only dashboard (Phase 5B) can list/filter cases without
    # re-deriving this from the original Appointment, which CaseRecord
    # otherwise has no link back to once a case finishes.
    payer_id: str | None = None
    procedure_codes: list[str] | None = None
    # Set only by _write_record, from the exact AuthoritativeBenefit that
    # backed the accepted submit_coverage call — i.e. only ever populated
    # for a VERIFIED case. Never set on a FLAGGED record: a mismatch or
    # escalation means nothing was actually verified, and this field must
    # not imply otherwise (same "never display a fabricated verified
    # outcome" principle as patient_portion below). Exists so a read-only
    # dashboard (Phase 5B) can show the verified benefit fields without
    # re-deriving them from trace[].outcome_summary prose.
    verified_benefit: AuthoritativeBenefit | None = None
    patient_portion: PatientPortion | None = None
    escalation: EscalationReason | None = None
    trace: list[ToolCallRecord] = []
    call_reference_number: str | None = None
    transcript: list[str] | None = None
    # Set once, by agent.py's _finish(), at the same point trace is
    # attached — never by any Store implementation — so every persisted
    # record (regardless of backend) has a uniform "when did this case
    # finish" timestamp for display, without needing to derive one from
    # trace[-1].timestamp (which is absent for a case that escalates
    # before any tool call ever succeeds, e.g. an immediate planner_error).
    updated_at: datetime | None = None
    # Explicit, persisted evidence that pm_client.write_record() was
    # actually called and returned without raising — set only inside
    # _write_record, right after that call. A dashboard must read this
    # rather than inferring write-back from status == VERIFIED (today
    # those always coincide because MockPMClient never fails, but this
    # field is what stays correct once a real PM client with retry/failure
    # exists — Phase 5 proper).
    pm_write_back_completed: bool = False
    # Which Planner implementation drove this case's decisions — read from
    # Planner.source_label (an interface-level attribute every
    # implementation sets), never from agent.py introspecting a concrete
    # class. "offline_scripted" for OfflinePlanner/any scripted test
    # planner (the Planner base class default); "bedrock" only for
    # BedrockPlanner. One planner drives an entire case in this codebase's
    # design, so this single field accurately describes every trace entry.
    planner_source: str | None = None
