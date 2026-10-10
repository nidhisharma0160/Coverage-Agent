"""Authoritative-value extraction and field-by-field validation.

Safety-critical module (CLAUDE.md rules 2/3/9): the model's submit_coverage
claim must never be trusted without being checked here against a
payer-authoritative or rep-confirmed source, and any missing/conflicting/
ambiguous payer data must surface as a distinct, escalation-worthy outcome
rather than being silently defaulted.

Raw-271 shape (spec section 9): a `benefitsInformation` list of items, each
with a `code` (1 active / 6,7,8 inactive / A coinsurance / C deductible /
F annual-max limitation / I non-covered), optional `timeQualifierCode`
("29" = remaining), `benefitAmount`, `benefitPercent`, `procedureCodes`
(which specific procedures this line applies to), `serviceTypeCodes` (which
EB service categories, e.g. "35" for dental), `inPlanNetworkIndicatorCode`
("Y"/"N"). Payers choose which items to send, so every field may be absent.

IMPORTANT: the fixtures this module is tested against (fixtures/stedi/) are
synthetic examples we authored, not a verified specimen of live Stedi 271
output. The code+qualifier matching below is a best-effort, conservative
reading of Stedi's documentation (spec section 9) — it has never been run
against a real payer response (that is Phase 3 scope). Where the real shape
is genuinely uncertain, this module is written to escalate (return None /
raise) rather than guess, by design — see the coverage-confirmation
discussion below.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from coverage_agent.models import (
    AuthoritativeBenefit,
    BenefitReading,
    FieldMismatch,
    ValidationResult,
)

_REMAINING_QUALIFIER = "29"
_ACTIVE_CODE = "1"
_INACTIVE_CODES = {"6", "7", "8"}
_COINSURANCE_CODE = "A"
_DEDUCTIBLE_CODE = "C"
_ANNUAL_MAX_CODE = "F"
_NON_COVERED_CODE = "I"

# Spec section 9: "Dental checks use service type code 35." Phase 1 only
# handles dental (PlanType.DENTAL), so this is a fixed expectation for now,
# not a configurable lookup — Phase 8 (medical) will need its own code(s).
_DENTAL_SERVICE_TYPE_CODE = "35"

_NUMERIC_TOLERANCE = Decimal("0.01")


class MalformedPayerResponseError(Exception):
    """Raised when the raw payer response does not have the expected shape at
    all (missing/non-list benefitsInformation, or an item without a code).
    Distinct from a merely incomplete-but-well-formed response.
    """


class ConflictingPayerDataError(Exception):
    """Raised when the same payer response reports two different values for
    the same field (e.g. both active and inactive, or two different deductible
    amounts). This is the payer's own data disagreeing with itself.
    """

    def __init__(self, field: str, values: list[Any]):
        self.field = field
        self.values = values
        super().__init__(f"Conflicting values for {field!r}: {values}")


def _to_decimal(value: Any) -> Decimal:
    """Convert via str() first so a JSON-sourced float (e.g. 0.8) round-trips
    exactly instead of picking up binary floating-point artifacts.
    """
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise MalformedPayerResponseError(f"Not a numeric benefit value: {value!r}") from exc


def _item_applies(item: dict[str, Any], procedure_codes: set[str]) -> bool:
    """Whether a benefitsInformation line is in scope for this case at all.

    A line scoped to specific procedure codes, service types, or an
    out-of-network rate that does not match this case is not applicable here
    — using it would mean treating a line meant for a different procedure/
    network as universally applicable, which is exactly what we must avoid.
    A line with NO such qualifier is assumed plan-wide (the normal shape for
    deductible/annual-max/coinsurance lines) and passes through.
    """
    item_procedures = item.get("procedureCodes")
    if item_procedures is not None and not (set(item_procedures) & procedure_codes):
        return False

    item_service_types = item.get("serviceTypeCodes")
    if item_service_types is not None and _DENTAL_SERVICE_TYPE_CODE not in item_service_types:
        return False

    network = item.get("inPlanNetworkIndicatorCode")
    if network is not None and network != "Y":
        return False

    return True


def _explicitly_procedure_matched(item: dict[str, Any], procedure_codes: set[str]) -> bool:
    """Whether this line names the exact procedure being billed — the bar
    required to make a *coverage* determination (CLAUDE.md/spec: unknown
    coverage must escalate, never be inferred from the absence of an
    exclusion). Plan-wide fields (deductible, annual max, coinsurance) do not
    need this; coverage confirmation/exclusion does.
    """
    item_procedures = item.get("procedureCodes")
    if item_procedures is None:
        return False
    return bool(set(item_procedures) & procedure_codes)


def extract_authoritative(
    raw_271: dict[str, Any], procedure_codes: list[str]
) -> AuthoritativeBenefit:
    """Pull active/covered/coinsurance/deductible/annual-max out of a raw
    Stedi-271-shaped dict, scoped to `procedure_codes` (the appointment's
    billed procedure(s)). Missing fields become None, never zero/false.
    Internally conflicting values raise ConflictingPayerDataError; a response
    that doesn't have the expected shape at all raises
    MalformedPayerResponseError.

    `covered` is the field this function is most conservative about: it stays
    None unless a line *explicitly naming one of procedure_codes* confirms
    coverage (active, procedure-matched) or exclusion (`I`, procedure-matched).
    A plan being active, or the mere absence of an `I` line, is NOT evidence
    of coverage for a specific procedure — many plans exclude specific
    procedures (implants, cosmetic work) while remaining active overall.
    """
    items = raw_271.get("benefitsInformation")
    if not isinstance(items, list):
        raise MalformedPayerResponseError(
            f"Expected 'benefitsInformation' to be a list, got {type(items).__name__}"
        )

    procedure_code_set = set(procedure_codes)

    active_values: set[bool] = set()
    covered_values: set[bool] = set()
    coinsurance_values: list[Decimal] = []
    deductible_values: list[Decimal] = []
    annual_max_values: list[Decimal] = []

    for item in items:
        if not isinstance(item, dict) or "code" not in item:
            raise MalformedPayerResponseError(
                f"benefitsInformation item missing 'code': {item!r}"
            )
        if not _item_applies(item, procedure_code_set):
            continue

        code = item["code"]
        qualifier = item.get("timeQualifierCode")
        procedure_matched = _explicitly_procedure_matched(item, procedure_code_set)

        if code == _ACTIVE_CODE:
            active_values.add(True)
            if procedure_matched:
                covered_values.add(True)
        elif code in _INACTIVE_CODES:
            active_values.add(False)
        elif code == _NON_COVERED_CODE:
            if procedure_matched:
                covered_values.add(False)
            # Else: an exclusion line with no procedure qualifier (or one that
            # doesn't match) is ambiguous for THIS case — do not assume
            # excluded, and do not assume covered either. Leave unresolved.
        elif code == _COINSURANCE_CODE:
            # No "remaining" qualifier requirement here: a coinsurance rate
            # is not a balance, so a time qualifier is not expected on it
            # (unlike C/F below). Treating a bare rate line as inapplicable
            # would make every real coinsurance line "incomplete" by
            # construction, which is wrong, not just conservative.
            if "benefitPercent" in item:
                coinsurance_values.append(_to_decimal(item["benefitPercent"]))
        elif code == _DEDUCTIBLE_CODE and qualifier == _REMAINING_QUALIFIER:
            if "benefitAmount" in item:
                deductible_values.append(_to_decimal(item["benefitAmount"]))
        elif code == _ANNUAL_MAX_CODE and qualifier == _REMAINING_QUALIFIER:
            if "benefitAmount" in item:
                annual_max_values.append(_to_decimal(item["benefitAmount"]))
        # Unrecognized codes (and non-remaining C/F lines) are intentionally
        # ignored — not every payer sends the same structure.

    if len(active_values) > 1:
        raise ConflictingPayerDataError("active", sorted(active_values))
    active = next(iter(active_values)) if active_values else None

    if len(covered_values) > 1:
        raise ConflictingPayerDataError("covered", sorted(covered_values))
    covered = next(iter(covered_values)) if covered_values else None

    def _resolve(values: list[Decimal], field: str) -> Decimal | None:
        if not values:
            return None
        if len(set(values)) > 1:
            raise ConflictingPayerDataError(field, values)
        return values[0]

    coinsurance_percent = _resolve(coinsurance_values, "coinsurance_percent")
    deductible_remaining = _resolve(deductible_values, "deductible_remaining")
    annual_max_remaining = _resolve(annual_max_values, "annual_max_remaining")

    return AuthoritativeBenefit(
        active=active,
        covered=covered,
        coinsurance_percent=coinsurance_percent,
        deductible_remaining=deductible_remaining,
        annual_max_remaining=annual_max_remaining,
        source="stedi_271",
    )


def extract_authoritative_from_phone(rep_confirmed: dict[str, Any]) -> AuthoritativeBenefit:
    """Build an AuthoritativeBenefit from rep-confirmed read-back values
    collected during a phone call (source="phone_readback"). Not implemented
    yet — the phone read-back state machine that produces rep_confirmed data
    is Phase 2 scope (phone/verifier.py).
    """
    raise NotImplementedError(
        "extract_authoritative_from_phone is not implemented yet (Phase 2)"
    )


_COMPARABLE_FIELDS = (
    "active",
    "covered",
    "coinsurance_percent",
    "deductible_remaining",
    "annual_max_remaining",
    "copay",
    "out_of_pocket_max_remaining",
)


def _values_match(payer_value: Any, model_value: Any) -> bool:
    if payer_value is None and model_value is None:
        return True
    if payer_value is None or model_value is None:
        return False
    if isinstance(payer_value, bool) or isinstance(model_value, bool):
        return bool(payer_value) == bool(model_value)
    payer_decimal = payer_value if isinstance(payer_value, Decimal) else Decimal(str(payer_value))
    model_decimal = model_value if isinstance(model_value, Decimal) else Decimal(str(model_value))
    return abs(payer_decimal - model_decimal) <= _NUMERIC_TOLERANCE


def compare_reading(
    model_reading: BenefitReading, authoritative: AuthoritativeBenefit
) -> ValidationResult:
    """Compare every field the model claims via submit_coverage against the
    authoritative source. A field is accepted only if both sides agree it is
    unknown (None/None) or their values match within tolerance. Any other
    disagreement — including the model claiming a value the payer never
    reported, or omitting a value the payer did report — is a mismatch.
    """
    mismatches: list[FieldMismatch] = []
    for field in _COMPARABLE_FIELDS:
        payer_value = getattr(authoritative, field)
        model_value = getattr(model_reading, field)
        if not _values_match(payer_value, model_value):
            mismatches.append(
                FieldMismatch(field=field, payer_value=payer_value, model_value=model_value)
            )

    return ValidationResult(accepted=len(mismatches) == 0, mismatches=mismatches)
