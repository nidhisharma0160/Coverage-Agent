"""TDD for calculator.py — the only place a patient-responsibility dollar
amount is ever computed (CLAUDE.md rule 1).

Dental math model (documented here since it's the spec for the code that
follows): given deductible_remaining, coinsurance_percent (fraction the PLAN
pays), annual_max_remaining, and allowed_amount (the payer-priced amount —
NOT necessarily the billed fee; see calculator.py's module docstring) —
  1. deductible_applied = min(deductible_remaining, allowed_amount); patient
     owes 100% of this portion.
  2. remainder = allowed_amount - deductible_applied is split by coinsurance:
     plan_share = remainder * coinsurance_percent,
     patient_share = remainder * (1 - coinsurance_percent).
  3. plan_share is capped by annual_max_remaining; any excess shifts to the
     patient (this is what "exhausted annual maximum" means in practice).
  4. total patient portion = deductible_applied + patient_share, clamped to
     [0, allowed_amount], rounded to the cent with ROUND_HALF_UP.

All monetary values are Decimal — never float — for deterministic rounding.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from coverage_agent.calculator import (
    CoverageInactiveError,
    IncompleteBenefitDataError,
    ProcedureNotCoveredError,
    calculate_dental_patient_portion,
    calculate_medical_patient_portion,
    calculate_patient_portion,
    synthetic_allowed_amount,
)
from coverage_agent.models import AuthoritativeBenefit, PlanType


def dental_benefit(**overrides: object) -> AuthoritativeBenefit:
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


class TestNormalPath:
    def test_deductible_then_coinsurance_split(self) -> None:
        # allowed=200, deductible=50 -> 150 left, plan pays 80% (120), patient 20% (30)
        # patient total = 50 + 30 = 80
        benefit = dental_benefit(
            deductible_remaining=Decimal("50.0"), coinsurance_percent=Decimal("0.8")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("80.00")
        assert result.plan_type == PlanType.DENTAL

    def test_basis_is_human_readable_and_non_empty(self) -> None:
        benefit = dental_benefit()
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert isinstance(result.basis, str)
        assert len(result.basis) > 0

    def test_plan_pays_full_coinsurance_when_percent_is_one(self) -> None:
        benefit = dental_benefit(
            coinsurance_percent=Decimal("1.0"), annual_max_remaining=Decimal("1000.0")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("50.00")

    def test_plan_pays_nothing_when_percent_is_zero(self) -> None:
        benefit = dental_benefit(
            coinsurance_percent=Decimal("0.0"), annual_max_remaining=Decimal("1000.0")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("200.00")


class TestBoundaryConditions:
    def test_zero_deductible_remaining(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("0.0"), coinsurance_percent=Decimal("0.8")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("40.00")

    def test_deductible_exceeds_allowed_amount(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("500.0"), coinsurance_percent=Decimal("0.8")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("200.00")

    def test_annual_maximum_exhausted(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("0.0"),
            coinsurance_percent=Decimal("0.8"),
            annual_max_remaining=Decimal("0.0"),
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("200.00")

    def test_annual_maximum_partially_exhausted(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("0.0"),
            coinsurance_percent=Decimal("0.8"),
            annual_max_remaining=Decimal("50.0"),
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("150.00")

    def test_zero_allowed_amount(self) -> None:
        benefit = dental_benefit()
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("0.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("0.00")

    def test_result_never_exceeds_allowed_amount(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("9999.0"),
            coinsurance_percent=Decimal("0.0"),
            annual_max_remaining=Decimal("0.0"),
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("200.00")

    def test_result_never_negative(self) -> None:
        benefit = dental_benefit(
            coinsurance_percent=Decimal("1.0"), annual_max_remaining=Decimal("9999.0")
        )
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("0.0"), is_synthetic_estimate=False
        )

        assert result.amount >= Decimal("0.0")


class TestDeterministicRounding:
    def test_half_up_rounds_up_at_the_half_cent(self) -> None:
        # remainder=100.005 after coinsurance split should round to .01 up,
        # not down (ROUND_HALF_UP, not banker's rounding).
        benefit = dental_benefit(
            deductible_remaining=Decimal("0.0"),
            coinsurance_percent=Decimal("0.5"),
            annual_max_remaining=Decimal("1000.0"),
        )
        # patient share = 0.5 * 33.33 = 16.665 -> rounds to 16.67 (half up)
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("33.33"), is_synthetic_estimate=False
        )

        assert result.amount == Decimal("16.67")

    def test_rounding_is_deterministic_across_repeated_calls(self) -> None:
        benefit = dental_benefit(
            deductible_remaining=Decimal("0.0"),
            coinsurance_percent=Decimal("0.5"),
            annual_max_remaining=Decimal("1000.0"),
        )
        results = {
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("33.33"), is_synthetic_estimate=False
            ).amount
            for _ in range(5)
        }

        assert len(results) == 1


class TestEscalationOnIncompleteOrInvalidData:
    @pytest.mark.parametrize(
        "field",
        ["coinsurance_percent", "deductible_remaining", "annual_max_remaining"],
    )
    def test_missing_required_field_raises_incomplete_data_error(self, field: str) -> None:
        benefit = dental_benefit(**{field: None})

        with pytest.raises(IncompleteBenefitDataError) as exc_info:
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

        assert field in exc_info.value.missing_fields

    def test_missing_active_raises_incomplete_data_error(self) -> None:
        benefit = dental_benefit(active=None)

        with pytest.raises(IncompleteBenefitDataError) as exc_info:
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

        assert "active" in exc_info.value.missing_fields

    def test_unknown_coverage_raises_incomplete_data_error(self) -> None:
        # The core regression: covered=None must escalate, never be treated
        # as if it were True (verify) or False (non-covered) by default.
        benefit = dental_benefit(covered=None)

        with pytest.raises(IncompleteBenefitDataError) as exc_info:
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

        assert "covered" in exc_info.value.missing_fields

    def test_unknown_coverage_takes_priority_over_other_missing_fields_cleanly(self) -> None:
        # Whichever order checks run in, covered=None must still surface as
        # exactly "covered" missing, not be silently skipped.
        benefit = dental_benefit(
            covered=None, coinsurance_percent=None, deductible_remaining=None
        )

        with pytest.raises(IncompleteBenefitDataError) as exc_info:
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

        assert "covered" in exc_info.value.missing_fields

    def test_inactive_coverage_raises_coverage_inactive_error_without_needing_other_fields(
        self,
    ) -> None:
        benefit = dental_benefit(
            active=False,
            covered=None,
            coinsurance_percent=None,
            deductible_remaining=None,
            annual_max_remaining=None,
        )

        with pytest.raises(CoverageInactiveError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

    def test_non_covered_procedure_raises_procedure_not_covered_error(self) -> None:
        benefit = dental_benefit(
            active=True,
            covered=False,
            coinsurance_percent=None,
            deductible_remaining=None,
            annual_max_remaining=None,
        )

        with pytest.raises(ProcedureNotCoveredError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

    def test_negative_allowed_amount_rejected(self) -> None:
        benefit = dental_benefit()

        with pytest.raises(ValueError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("-1.0"), is_synthetic_estimate=False
            )

    def test_negative_deductible_remaining_rejected(self) -> None:
        benefit = dental_benefit(deductible_remaining=Decimal("-10.0"))

        with pytest.raises(ValueError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

    def test_negative_annual_max_remaining_rejected(self) -> None:
        benefit = dental_benefit(annual_max_remaining=Decimal("-10.0"))

        with pytest.raises(ValueError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

    def test_coinsurance_percent_out_of_range_rejected(self) -> None:
        benefit = dental_benefit(coinsurance_percent=Decimal("1.5"))

        with pytest.raises(ValueError):
            calculate_dental_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )


class TestIsSyntheticEstimateLabeling:
    def test_synthetic_estimate_is_flagged_structurally_and_in_basis_text(self) -> None:
        benefit = dental_benefit()
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=True
        )

        assert result.is_synthetic_estimate is True
        assert "SYNTHETIC DEMO ESTIMATE" in result.basis

    def test_non_synthetic_estimate_is_not_flagged(self) -> None:
        benefit = dental_benefit()
        result = calculate_dental_patient_portion(
            benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.is_synthetic_estimate is False
        assert "SYNTHETIC" not in result.basis

    def test_is_synthetic_estimate_has_no_default_value(self) -> None:
        import inspect

        params = inspect.signature(calculate_dental_patient_portion).parameters
        assert params["is_synthetic_estimate"].default is inspect.Parameter.empty


class TestCopayDoesNotAffectDentalTotal:
    """Safety audit (requested explicitly, not a spec change): copay is a
    MEDICAL-plan concept per docs/REQUIREMENTS.md FR-15 (dental: deductible,
    coinsurance, annual max only) / FR-16 (medical: copay, deductible,
    coinsurance, out-of-pocket max). calculate_dental_patient_portion's
    source never references `benefit.copay` at all — so an unknown copay is
    never silently defaulted to zero inside this calculation, because
    copay is never consumed by it in the first place, by design.

    This is spec-compliant today. The residual, NOT resolved here per "do
    not change financial rules without explicit review": if a real/live
    dental response ever reports a genuine nonzero copay, these tests prove
    it would currently be silently excluded from the patient's total
    (validator.compare_reading would still require the model's reading to
    match it, but calculator.py would not add it in) — see the Phase 5B.1
    report for this flagged as an open question.
    """

    def test_unknown_copay_does_not_change_the_total(self) -> None:
        with_unknown_copay = dental_benefit(copay=None)
        result = calculate_dental_patient_portion(
            with_unknown_copay, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )
        assert result.amount == Decimal("80.00")

    def test_a_present_nonzero_copay_is_silently_excluded_from_the_total(self) -> None:
        """Documents the actual, current behavior precisely: a nonzero
        copay produces the IDENTICAL total to no copay at all — proving
        copay has zero influence on calculate_dental_patient_portion,
        rather than merely "not crashing."
        """
        without_copay = calculate_dental_patient_portion(
            dental_benefit(copay=None),
            allowed_amount=Decimal("200.0"),
            is_synthetic_estimate=False,
        )
        with_copay = calculate_dental_patient_portion(
            dental_benefit(copay=Decimal("25.00")),
            allowed_amount=Decimal("200.0"),
            is_synthetic_estimate=False,
        )
        assert with_copay.amount == without_copay.amount == Decimal("80.00")

    def test_calculation_source_never_references_copay(self) -> None:
        import inspect

        source = inspect.getsource(calculate_dental_patient_portion)
        assert "copay" not in source
        assert "out_of_pocket" not in source


class TestMissingAllowedAmount:
    """allowed_amount is a required, non-optional parameter — there is no
    default and no fallback to a billed fee inside the real calculation
    function. "Missing" is therefore caught structurally (a TypeError at the
    call site), not by a runtime None-check inside the function.
    """

    def test_allowed_amount_has_no_default_value(self) -> None:
        import inspect

        params = inspect.signature(calculate_dental_patient_portion).parameters
        assert params["allowed_amount"].default is inspect.Parameter.empty

    def test_calling_without_allowed_amount_raises_type_error(self) -> None:
        benefit = dental_benefit()
        with pytest.raises(TypeError):
            calculate_dental_patient_portion(benefit)  # type: ignore[call-arg]


class TestSyntheticAllowedAmount:
    """The MVP-only billed-fee-equals-allowed-amount stand-in. Must be an
    explicit, separately-named call — never baked into the real calculation.
    """

    def test_returns_the_billed_fee_unchanged(self) -> None:
        assert synthetic_allowed_amount(Decimal("200.00")) == Decimal("200.00")

    def test_zero_fee_is_a_valid_edge_case(self) -> None:
        assert synthetic_allowed_amount(Decimal("0")) == Decimal("0")

    def test_calculate_dental_patient_portion_has_no_fee_to_allowed_conversion_itself(
        self,
    ) -> None:
        # Guards against someone later "helpfully" re-adding an implicit
        # fee->allowed_amount shortcut inside the real calculation function.
        import inspect

        source = inspect.getsource(calculate_dental_patient_portion)
        assert "synthetic_allowed_amount" not in source
        assert "procedure_fee" not in source


class TestNeverCalculatesFromModelSuppliedAmounts:
    def test_function_signature_has_no_amount_or_dollar_parameter(self) -> None:
        import inspect

        params = inspect.signature(calculate_dental_patient_portion).parameters
        assert "amount" not in params
        assert "patient_portion" not in params
        assert set(params) == {"benefit", "allowed_amount", "is_synthetic_estimate"}


class TestPlanTypeDispatch:
    def test_dental_dispatches_to_dental_calculation(self) -> None:
        benefit = dental_benefit()
        result = calculate_patient_portion(
            PlanType.DENTAL, benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
        )

        assert result.plan_type == PlanType.DENTAL
        assert result.amount == Decimal("80.00")
        assert result.is_synthetic_estimate is False

    def test_medical_is_not_implemented_in_this_phase(self) -> None:
        benefit = dental_benefit()
        with pytest.raises(NotImplementedError):
            calculate_patient_portion(
                PlanType.MEDICAL,
                benefit,
                allowed_amount=Decimal("200.0"),
                is_synthetic_estimate=False,
            )

    def test_medical_calculation_itself_is_not_implemented_in_this_phase(self) -> None:
        benefit = dental_benefit()
        with pytest.raises(NotImplementedError):
            calculate_medical_patient_portion(
                benefit, allowed_amount=Decimal("200.0"), is_synthetic_estimate=False
            )

    def test_unknown_plan_type_rejected(self) -> None:
        benefit = dental_benefit()
        with pytest.raises(ValueError):
            calculate_patient_portion(
                "vision",  # type: ignore[arg-type]
                benefit,
                allowed_amount=Decimal("200.0"),
                is_synthetic_estimate=False,
            )
