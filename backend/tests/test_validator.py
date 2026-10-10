"""TDD for validator.py — the safety-critical module that (a) extracts
authoritative benefit fields out of a raw, Stedi-271-shaped payer response and
(b) compares the model's submit_coverage claim against that authoritative
source field by field.

Raw-271 shape assumed here (spec section 9): a `benefitsInformation` list of
items, each with a `code` (1 active / 6,7,8 inactive / A coinsurance / C
deductible / F annual-max-limitation / I non-covered), optional
`timeQualifierCode` ("29" = remaining), `benefitAmount`, `benefitPercent`,
`procedureCodes`, `serviceTypeCodes`, `inPlanNetworkIndicatorCode`. Payers
choose which items to include, so every field may be absent, and two payers'
responses are never assumed to share a structure. These fixtures are
synthetic examples we authored — not a verified specimen of live Stedi output
(that is explicitly Phase 3 scope).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from coverage_agent.models import AuthoritativeBenefit, BenefitReading
from coverage_agent.validator import (
    ConflictingPayerDataError,
    MalformedPayerResponseError,
    _to_decimal,
    compare_reading,
    extract_authoritative,
    extract_authoritative_from_phone,
)

PROC = ["D7140"]
OTHER_PROC = ["D6010"]


def bi(*items: dict[str, object]) -> dict[str, object]:
    """Build a raw 271 payload from benefitsInformation items."""
    return {"benefitsInformation": list(items)}


def extract(raw: dict[str, object], procedure_codes: list[str] = PROC) -> AuthoritativeBenefit:
    return extract_authoritative(raw, procedure_codes)


class TestExtractAuthoritativeNormalPath:
    def test_full_response_with_procedure_confirmed_coverage(self) -> None:
        raw = bi(
            {"code": "1", "procedureCodes": PROC},
            {"code": "A", "benefitPercent": 0.8, "timeQualifierCode": "29"},
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
            {"code": "F", "benefitAmount": 1000.0, "timeQualifierCode": "29"},
        )
        result = extract(raw)

        assert result.active is True
        assert result.covered is True
        assert result.coinsurance_percent == Decimal("0.8")
        assert result.deductible_remaining == Decimal("50.0")
        assert result.annual_max_remaining == Decimal("1000.0")
        assert result.source == "stedi_271"

    @pytest.mark.parametrize("inactive_code", ["6", "7", "8"])
    def test_inactive_codes(self, inactive_code: str) -> None:
        raw = bi({"code": inactive_code})
        result = extract(raw)

        assert result.active is False

    def test_non_covered_flag_with_matching_procedure_code(self) -> None:
        raw = bi({"code": "1"}, {"code": "I", "procedureCodes": PROC})
        result = extract(raw)

        assert result.covered is False

    def test_coinsurance_line_without_time_qualifier_still_applies(self) -> None:
        # A coinsurance rate is not a balance; requiring a "remaining"
        # qualifier on it (as we correctly do for C/F) would make every real
        # percentage line look incomplete. This is the parsing bug fix.
        raw = bi({"code": "A", "benefitPercent": 0.8})
        result = extract(raw)

        assert result.coinsurance_percent == Decimal("0.8")

    def test_string_numeric_values_are_parsed_exactly_via_decimal(self) -> None:
        raw = bi(
            {"code": "C", "benefitAmount": "50.00", "timeQualifierCode": "29"},
            {"code": "A", "benefitPercent": "0.8"},
        )
        result = extract(raw)

        assert result.deductible_remaining == Decimal("50.00")
        assert result.coinsurance_percent == Decimal("0.8")

    def test_float_sourced_amount_has_no_binary_artifact(self) -> None:
        # 0.1 + 0.2 != 0.3 in binary float; converting via str() first avoids
        # that artifact leaking into a patient-facing dollar figure.
        raw = bi({"code": "C", "benefitAmount": 33.33, "timeQualifierCode": "29"})
        result = extract(raw)

        assert result.deductible_remaining == Decimal("33.33")


class TestCoverageConfirmationRequiresProcedureApplicableEvidence:
    """Regression tests for the coverage-confirmation bug: covered must never
    be inferred from the mere absence of an exclusion code, and an exclusion
    (or confirmation) line must name the specific procedure to count.
    """

    def test_missing_coverage_evidence_stays_unknown_even_when_active(self) -> None:
        # Active, full deductible/coinsurance/annual-max, but NOTHING names
        # this specific procedure as covered or excluded. Must be None, not
        # inferred True from the absence of an "I" line.
        raw = bi(
            {"code": "1"},
            {"code": "A", "benefitPercent": 0.8},
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
            {"code": "F", "benefitAmount": 1000.0, "timeQualifierCode": "29"},
        )
        result = extract(raw)

        assert result.active is True
        assert result.covered is None

    def test_ambiguous_exclusion_with_no_procedure_qualifier_stays_unknown(self) -> None:
        # An "I" line with no procedureCodes at all could mean "nothing is
        # covered" or could just be missing metadata — ambiguous, so it must
        # NOT be read as a confirmed exclusion for this case.
        raw = bi({"code": "1"}, {"code": "I"})
        result = extract(raw)

        assert result.covered is None

    def test_exclusion_for_a_different_procedure_does_not_apply_here(self) -> None:
        # The exclusion line explicitly names a DIFFERENT procedure (e.g.
        # implants). It must not mark OUR procedure as non-covered.
        raw = bi({"code": "1"}, {"code": "I", "procedureCodes": OTHER_PROC})
        result = extract(raw)

        assert result.covered is None

    def test_affirmative_confirmation_for_a_different_procedure_does_not_apply_here(
        self,
    ) -> None:
        raw = bi({"code": "1", "procedureCodes": OTHER_PROC})
        result = extract(raw)

        assert result.covered is None

    def test_conflicting_coverage_signals_for_the_same_procedure_raise(self) -> None:
        raw = bi(
            {"code": "1", "procedureCodes": PROC},
            {"code": "I", "procedureCodes": PROC},
        )
        with pytest.raises(ConflictingPayerDataError):
            extract(raw)


class TestServiceTypeAndNetworkApplicability:
    def test_line_scoped_to_a_different_service_type_is_ignored(self) -> None:
        # e.g. a medical (30) line riding along in a mixed response must not
        # influence a dental check.
        raw = bi(
            {"code": "1", "procedureCodes": PROC},
            {
                "code": "A",
                "benefitPercent": 0.5,
                "serviceTypeCodes": ["30"],
            },
        )
        result = extract(raw)

        assert result.coinsurance_percent is None

    def test_line_scoped_to_matching_service_type_applies(self) -> None:
        raw = bi({"code": "A", "benefitPercent": 0.8, "serviceTypeCodes": ["35"]})
        result = extract(raw)

        assert result.coinsurance_percent == Decimal("0.8")

    def test_out_of_network_line_is_not_applied_to_default_in_network_estimate(self) -> None:
        raw = bi(
            {
                "code": "C",
                "benefitAmount": 500.0,
                "timeQualifierCode": "29",
                "inPlanNetworkIndicatorCode": "N",
            }
        )
        result = extract(raw)

        assert result.deductible_remaining is None

    def test_in_network_line_applies(self) -> None:
        raw = bi(
            {
                "code": "C",
                "benefitAmount": 50.0,
                "timeQualifierCode": "29",
                "inPlanNetworkIndicatorCode": "Y",
            }
        )
        result = extract(raw)

        assert result.deductible_remaining == Decimal("50.0")


class TestExtractAuthoritativeMissingFields:
    def test_empty_benefits_information_leaves_everything_unknown(self) -> None:
        result = extract(bi())

        assert result.active is None
        assert result.covered is None
        assert result.coinsurance_percent is None
        assert result.deductible_remaining is None
        assert result.annual_max_remaining is None

    def test_missing_coinsurance_only(self) -> None:
        raw = bi(
            {"code": "1"},
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
            {"code": "F", "benefitAmount": 1000.0, "timeQualifierCode": "29"},
        )
        result = extract(raw)

        assert result.coinsurance_percent is None
        assert result.active is True

    def test_deductible_without_remaining_qualifier_is_treated_as_unknown(self) -> None:
        # A "C" line with no (or a non-"29") time qualifier reports a total,
        # not a remaining balance — we must not conflate the two.
        raw = bi({"code": "C", "benefitAmount": 500.0, "timeQualifierCode": "01"})
        result = extract(raw)

        assert result.deductible_remaining is None

    def test_annual_max_without_remaining_qualifier_is_treated_as_unknown(self) -> None:
        raw = bi({"code": "F", "benefitAmount": 2000.0})
        result = extract(raw)

        assert result.annual_max_remaining is None

    def test_unknown_code_is_ignored_without_crashing(self) -> None:
        # A payer-specific code we don't model yet must not blow up extraction
        # for the fields we do understand (section 9: "payers decide which
        # items they return").
        raw = bi(
            {"code": "1"},
            {"code": "R", "benefitAmount": 999.0},
            {"code": "A", "benefitPercent": 0.8},
        )
        result = extract(raw)

        assert result.active is True
        assert result.coinsurance_percent == Decimal("0.8")


class TestExtractAuthoritativeConflicts:
    def test_active_and_inactive_codes_both_present_conflict(self) -> None:
        raw = bi({"code": "1"}, {"code": "6"})

        with pytest.raises(ConflictingPayerDataError):
            extract(raw)

    def test_two_inactive_codes_do_not_conflict(self) -> None:
        raw = bi({"code": "6"}, {"code": "7"})
        result = extract(raw)

        assert result.active is False

    def test_conflicting_deductible_amounts_raise(self) -> None:
        raw = bi(
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
            {"code": "C", "benefitAmount": 75.0, "timeQualifierCode": "29"},
        )

        with pytest.raises(ConflictingPayerDataError):
            extract(raw)

    def test_duplicate_matching_deductible_amounts_do_not_conflict(self) -> None:
        raw = bi(
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
            {"code": "C", "benefitAmount": 50.0, "timeQualifierCode": "29"},
        )
        result = extract(raw)

        assert result.deductible_remaining == Decimal("50.0")

    def test_conflicting_coinsurance_percent_raises(self) -> None:
        raw = bi(
            {"code": "A", "benefitPercent": 0.8},
            {"code": "A", "benefitPercent": 0.5},
        )

        with pytest.raises(ConflictingPayerDataError):
            extract(raw)

    def test_conflicting_annual_max_raises(self) -> None:
        raw = bi(
            {"code": "F", "benefitAmount": 1000.0, "timeQualifierCode": "29"},
            {"code": "F", "benefitAmount": 500.0, "timeQualifierCode": "29"},
        )

        with pytest.raises(ConflictingPayerDataError):
            extract(raw)


class TestExtractAuthoritativeMalformed:
    def test_missing_benefits_information_key_raises(self) -> None:
        with pytest.raises(MalformedPayerResponseError):
            extract({"somethingElse": True})

    def test_benefits_information_not_a_list_raises(self) -> None:
        with pytest.raises(MalformedPayerResponseError):
            extract({"benefitsInformation": "garbage-string"})

    def test_item_missing_code_raises(self) -> None:
        with pytest.raises(MalformedPayerResponseError):
            extract(bi({"benefitAmount": 50.0}))

    def test_non_numeric_benefit_amount_raises(self) -> None:
        with pytest.raises(MalformedPayerResponseError):
            extract(bi({"code": "C", "benefitAmount": "not-a-number", "timeQualifierCode": "29"}))


class TestExtractAuthoritativeMatchingCodeMissingValueKey:
    """A C/A/F line can report the right code+qualifier but omit the value
    itself (e.g. a payer sends the line as a placeholder). Must be treated as
    unknown, not crash.
    """

    def test_coinsurance_line_without_benefit_percent_key(self) -> None:
        raw = bi({"code": "A"})
        result = extract(raw)

        assert result.coinsurance_percent is None

    def test_deductible_line_without_benefit_amount_key(self) -> None:
        raw = bi({"code": "C", "timeQualifierCode": "29"})
        result = extract(raw)

        assert result.deductible_remaining is None

    def test_annual_max_line_without_benefit_amount_key(self) -> None:
        raw = bi({"code": "F", "timeQualifierCode": "29"})
        result = extract(raw)

        assert result.annual_max_remaining is None


class TestToDecimalHelper:
    def test_passes_through_an_already_decimal_value_unchanged(self) -> None:
        value = Decimal("50.00")
        assert _to_decimal(value) is value


class TestExtractAuthoritativeFromPhoneNotYetBuilt:
    def test_raises_not_implemented_in_this_phase(self) -> None:
        with pytest.raises(NotImplementedError):
            extract_authoritative_from_phone({})


def authoritative(**overrides: object) -> AuthoritativeBenefit:
    defaults: dict[str, object] = {
        "active": True,
        "covered": True,
        "coinsurance_percent": Decimal("0.8"),
        "deductible_remaining": Decimal("50.0"),
        "annual_max_remaining": Decimal("1000.0"),
        "source": "stedi_271",
    }
    defaults.update(overrides)
    return AuthoritativeBenefit(**defaults)  # type: ignore[arg-type]


def reading(**overrides: object) -> BenefitReading:
    defaults: dict[str, object] = {
        "active": True,
        "covered": True,
        "coinsurance_percent": Decimal("0.8"),
        "deductible_remaining": Decimal("50.0"),
        "annual_max_remaining": Decimal("1000.0"),
    }
    defaults.update(overrides)
    return BenefitReading(**defaults)  # type: ignore[arg-type]


class TestCompareReadingAccepts:
    def test_identical_values_accepted(self) -> None:
        result = compare_reading(reading(), authoritative())

        assert result.accepted is True
        assert result.mismatches == []

    def test_both_unknown_for_a_field_is_accepted(self) -> None:
        result = compare_reading(
            reading(coinsurance_percent=None), authoritative(coinsurance_percent=None)
        )

        assert result.accepted is True

    def test_both_unknown_coverage_is_accepted_but_still_unusable_downstream(self) -> None:
        # compare_reading only checks agreement; calculator.py is what refuses
        # to compute from an agreed-unknown covered value (tested there).
        result = compare_reading(reading(covered=None), authoritative(covered=None))

        assert result.accepted is True

    def test_numeric_within_decimal_tolerance_accepted(self) -> None:
        result = compare_reading(
            reading(deductible_remaining=Decimal("50.009")),
            authoritative(deductible_remaining=Decimal("50.0")),
        )

        assert result.accepted is True


class TestCompareReadingRejects:
    def test_model_invents_a_value_authoritative_does_not_have(self) -> None:
        result = compare_reading(
            reading(annual_max_remaining=Decimal("1500.0")),
            authoritative(annual_max_remaining=None),
        )

        assert result.accepted is False
        assert any(m.field == "annual_max_remaining" for m in result.mismatches)

    def test_model_omits_a_value_authoritative_has(self) -> None:
        result = compare_reading(
            reading(annual_max_remaining=None),
            authoritative(annual_max_remaining=Decimal("1000.0")),
        )

        assert result.accepted is False
        assert any(m.field == "annual_max_remaining" for m in result.mismatches)

    def test_model_invents_coverage_when_payer_data_is_unknown(self) -> None:
        # Unknown information must never be silently treated as False (or
        # True) by the model either — this is the "unknown never becomes
        # zero or false" safety regression for booleans.
        result = compare_reading(reading(covered=True), authoritative(covered=None))

        assert result.accepted is False
        assert any(m.field == "covered" for m in result.mismatches)

    def test_numeric_mismatch_beyond_tolerance_rejected(self) -> None:
        # The canonical demo moment: model misreads $150 for a true $1,500.
        result = compare_reading(
            reading(annual_max_remaining=Decimal("150.0")),
            authoritative(annual_max_remaining=Decimal("1500.0")),
        )

        assert result.accepted is False
        mismatch = next(m for m in result.mismatches if m.field == "annual_max_remaining")
        assert mismatch.payer_value == Decimal("1500.0")
        assert mismatch.model_value == Decimal("150.0")

    def test_boolean_active_mismatch_rejected(self) -> None:
        result = compare_reading(reading(active=True), authoritative(active=False))

        assert result.accepted is False
        assert any(m.field == "active" for m in result.mismatches)

    def test_boolean_covered_mismatch_rejected(self) -> None:
        result = compare_reading(reading(covered=True), authoritative(covered=False))

        assert result.accepted is False
        assert any(m.field == "covered" for m in result.mismatches)

    def test_multiple_mismatches_all_reported_not_just_first(self) -> None:
        result = compare_reading(
            reading(active=True, coinsurance_percent=Decimal("0.5")),
            authoritative(active=False, coinsurance_percent=Decimal("0.8")),
        )

        mismatched_fields = {m.field for m in result.mismatches}
        assert mismatched_fields == {"active", "coinsurance_percent"}
