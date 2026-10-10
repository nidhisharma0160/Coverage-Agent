"""Patient-portion calculation. The model never does this arithmetic
(CLAUDE.md rule 1) — write_record takes no amount from the model at all, and
every function here operates only on an already-validated AuthoritativeBenefit
plus an allowed_amount.

billed fee vs. allowed amount — do not confuse these:
  - The "billed fee" is what the practice charges for the procedure.
  - The "allowed amount" is what the payer's contract actually prices the
    procedure at; coinsurance and deductible apply against THIS, not the
    billed fee. For an in-network claim the allowed amount is typically less
    than (or equal to) the billed fee, and the provider writes off the
    difference — the patient is not responsible for that difference. This
    codebase has no way to look up a real allowed amount: that requires
    either a per-payer contracted fee schedule or actual claim adjudication,
    neither of which is built. See synthetic_allowed_amount() below for the
    explicit, MVP-only stand-in, and docs/RISKS.md section 4 for the gap this
    leaves for any real-world use.

Minimum verified inputs for a defensible dental patient-responsibility
estimate — all of the following must be known, not merely "not contradicted":
  - active is True
  - covered is True, and specifically confirmed by procedure-applicable
    evidence (validator.extract_authoritative never sets this from the mere
    absence of an exclusion code — see that module's docstring)
  - deductible_remaining, coinsurance_percent, annual_max_remaining
  - an allowed_amount from an authoritative source. For a SYNTHETIC_DEMO
    case (Appointment.data_source), synthetic_allowed_amount() may supply
    this; for a REAL_SOURCE case, only AuthoritativeBenefit.verified_allowed_amount
    may, and agent.py must escalate rather than call
    synthetic_allowed_amount() when that is absent — see agent._write_record.
Any one of these being unknown must escalate, never be defaulted.

Dental calculation model (given the inputs above):
  1. deductible_applied = min(deductible_remaining, allowed_amount). The
     patient owes all of this portion.
  2. The remainder (allowed_amount - deductible_applied) is split by
     coinsurance: coinsurance_percent is the fraction the PLAN pays (spec
     rule 7 — reps state the plan's percentage, not the patient's), so the
     patient's share of the remainder is remainder * (1 - coinsurance_percent).
  3. The plan's share of the remainder is capped by annual_max_remaining —
     this is what "exhausted annual maximum" means: the plan cannot pay past
     it, so any excess shifts to the patient.
  4. Total = deductible_applied + patient_coinsurance_share, clamped to
     [0, allowed_amount], rounded to the cent with ROUND_HALF_UP (deterministic
     — never banker's rounding, never float rounding).

This is an estimate against a snapshot of remaining benefits; it does not
model coordination of benefits across two plans (spec section 6 explicitly
scopes that out) and does not handle medical plans (Phase 8, stretch).

Copay audit (requested explicitly during the Phase 5B.1 dashboard polish
pass — see tests/test_calculator.py::TestCopayDoesNotAffectDentalTotal):
copay is a MEDICAL-plan concept per FR-15/FR-16 — this dental calculation
never reads benefit.copay at all, so an unknown copay cannot be silently
defaulted to zero within it. The flip side, left unresolved and NOT
changed here: a real/live dental response reporting a genuine nonzero
copay would currently be silently excluded from the total. Flagged for
explicit review, not fixed, per that session's instructions.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from coverage_agent.models import AuthoritativeBenefit, PatientPortion, PlanType

_REQUIRED_DENTAL_FIELDS = ("coinsurance_percent", "deductible_remaining", "annual_max_remaining")

_ZERO = Decimal("0")
_ONE = Decimal("1")
_CENT = Decimal("0.01")


class IncompleteBenefitDataError(Exception):
    """Raised when a required field is missing/unknown. Per CLAUDE.md rule 9,
    unknown information must escalate — it must never be defaulted to zero or
    guessed.
    """

    def __init__(self, missing_fields: list[str]):
        self.missing_fields = missing_fields
        super().__init__(f"Missing required benefit fields: {missing_fields}")


class CoverageInactiveError(Exception):
    """Raised when the payer reports the plan is not active. A determinate,
    complete result — not missing data — so it is distinct from
    IncompleteBenefitDataError.
    """


class ProcedureNotCoveredError(Exception):
    """Raised when the payer reports this specific procedure is excluded."""


def synthetic_allowed_amount(billed_fee: Decimal) -> Decimal:
    """MVP-ONLY SYNTHETIC ASSUMPTION: treats the practice's billed fee as if
    it were the payer's allowed amount.

    This does NOT hold in the real world: a payer's contracted allowed
    amount is frequently less than the billed fee, and the gap is a
    provider write-off the patient does not owe. Nothing in this codebase
    determines a real allowed amount — that requires either a per-payer
    contracted fee schedule or actual claim adjudication, and neither
    exists here (Phase 1, synthetic data only).

    Call this ONLY from synthetic/demo code paths (currently: agent.py's
    _write_record, driven by synthetic Appointment fixtures). Do not call it
    — and do not let any future real-Stedi/real-claim integration call it —
    as a stand-in for a real allowed amount; that would silently understate
    or overstate what the patient actually owes.
    """
    return billed_fee


def _validate_common_inputs(benefit: AuthoritativeBenefit, allowed_amount: Decimal) -> None:
    if allowed_amount < _ZERO:
        raise ValueError(f"allowed_amount must be >= 0, got {allowed_amount}")
    if benefit.deductible_remaining is not None and benefit.deductible_remaining < _ZERO:
        raise ValueError(
            f"deductible_remaining must be >= 0, got {benefit.deductible_remaining}"
        )
    if benefit.annual_max_remaining is not None and benefit.annual_max_remaining < _ZERO:
        raise ValueError(
            f"annual_max_remaining must be >= 0, got {benefit.annual_max_remaining}"
        )
    if benefit.coinsurance_percent is not None and not (
        _ZERO <= benefit.coinsurance_percent <= _ONE
    ):
        raise ValueError(
            "coinsurance_percent must be a fraction in [0, 1], "
            f"got {benefit.coinsurance_percent}"
        )


def calculate_dental_patient_portion(
    benefit: AuthoritativeBenefit, allowed_amount: Decimal, is_synthetic_estimate: bool
) -> PatientPortion:
    """Compute the patient's expected portion for a dental procedure against
    `allowed_amount` (the payer-priced amount — see module docstring; this is
    NOT necessarily the billed fee).

    `is_synthetic_estimate` has no default: the caller (agent.py) always
    knows exactly which path produced `allowed_amount` — the MVP demo
    stand-in for a SYNTHETIC_DEMO case, or a verified source for a
    REAL_SOURCE case — and must say so explicitly. This function stamps that
    flag onto the returned PatientPortion and into its human-readable basis
    text so a
    synthetic estimate is visibly labeled everywhere it is consumed.

    Must only be called with an AuthoritativeBenefit that has already passed
    validator.compare_reading — this function trusts its input completely and
    performs no cross-checking of its own, only structural/range validation.
    """
    _validate_common_inputs(benefit, allowed_amount)

    if benefit.active is None:
        raise IncompleteBenefitDataError(missing_fields=["active"])
    if benefit.active is False:
        raise CoverageInactiveError("Coverage is not active")

    if benefit.covered is None:
        raise IncompleteBenefitDataError(missing_fields=["covered"])
    if benefit.covered is False:
        raise ProcedureNotCoveredError("Procedure is explicitly excluded from coverage")

    missing = [f for f in _REQUIRED_DENTAL_FIELDS if getattr(benefit, f) is None]
    if missing:
        raise IncompleteBenefitDataError(missing_fields=missing)

    deductible_remaining = benefit.deductible_remaining
    coinsurance_percent = benefit.coinsurance_percent
    annual_max_remaining = benefit.annual_max_remaining
    assert deductible_remaining is not None
    assert coinsurance_percent is not None
    assert annual_max_remaining is not None

    deductible_applied = min(deductible_remaining, allowed_amount)
    remainder = allowed_amount - deductible_applied

    plan_share = remainder * coinsurance_percent
    patient_coinsurance_share = remainder - plan_share

    if plan_share > annual_max_remaining:
        plan_share = annual_max_remaining
        patient_coinsurance_share = remainder - plan_share

    total = deductible_applied + patient_coinsurance_share
    total = max(_ZERO, min(total, allowed_amount))
    total = total.quantize(_CENT, rounding=ROUND_HALF_UP)

    basis = (
        f"allowed_amount=${allowed_amount:.2f}, deductible_applied=${deductible_applied:.2f}, "
        f"plan_paid_pct={coinsurance_percent * 100:.0f}%, "
        f"plan_share=${plan_share:.2f} (annual_max_remaining=${annual_max_remaining:.2f}), "
        f"patient_coinsurance_share=${patient_coinsurance_share:.2f}"
    )
    if is_synthetic_estimate:
        basis = (
            "(SYNTHETIC DEMO ESTIMATE — billed fee treated as allowed amount, "
            "not an independently verified payer-contracted price) " + basis
        )

    return PatientPortion(
        plan_type=PlanType.DENTAL,
        amount=total,
        is_synthetic_estimate=is_synthetic_estimate,
        basis=basis,
        allowed_amount=allowed_amount,
        deductible_applied=deductible_applied,
        patient_coinsurance_share=patient_coinsurance_share,
    )


def calculate_medical_patient_portion(
    benefit: AuthoritativeBenefit, allowed_amount: Decimal, is_synthetic_estimate: bool
) -> PatientPortion:
    """Compute the patient's expected portion for a medical procedure from
    copay, deductible remaining, coinsurance, capped by out-of-pocket maximum
    remaining (medical plans have no annual maximum). Stretch scope (Phase 8).
    """
    raise NotImplementedError(
        "calculate_medical_patient_portion is not implemented yet (Phase 8, stretch)"
    )


def calculate_patient_portion(
    plan_type: PlanType,
    benefit: AuthoritativeBenefit,
    allowed_amount: Decimal,
    is_synthetic_estimate: bool,
) -> PatientPortion:
    """Dispatch to the plan-type-specific calculation."""
    if plan_type == PlanType.DENTAL:
        return calculate_dental_patient_portion(benefit, allowed_amount, is_synthetic_estimate)
    if plan_type == PlanType.MEDICAL:
        raise NotImplementedError(
            "Medical plan calculation is not implemented yet (Phase 8, stretch)"
        )
    raise ValueError(f"Unknown plan_type: {plan_type}")
