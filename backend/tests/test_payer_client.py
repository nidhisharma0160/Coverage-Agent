"""TDD for payer_client.py: FixtureClient (loads saved, Stedi-271-shaped
responses from fixtures/stedi/ so the whole pipeline can run with zero
network access) and StediEligibilityClient (Phase 3's live client, exercised
here exclusively through a fake injected HTTP client — no test in this file
ever opens a socket; conftest.block_network would fail the suite if one did).

payer_id in the FixtureClient tests doubles as the fixture filename (minus
.json) — a deliberate Phase 1 simplification over real Stedi payer IDs.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from coverage_agent.models import Appointment, DataSourceType, EligibilityOutcome
from coverage_agent.payer_client import (
    DEFAULT_STEDI_BASE_URL,
    EligibilityResponse,
    FixtureClient,
    HttpResponse,
    HttpxClientAdapter,
    StediEligibilityClient,
)
from coverage_agent.validator import ConflictingPayerDataError, extract_authoritative

FIXTURES_DIR = str(Path(__file__).resolve().parents[1] / "fixtures" / "stedi")


def appointment_for(payer_id: str, member_id: str = "SYN-0001") -> Appointment:
    return Appointment(
        appt_id="A1",
        payer_id=payer_id,
        procedure_codes=["D7140"],
        visit_date=date(2026, 10, 12),
        procedure_fee=200.0,
        patient_name="Falcon Dent",
        patient_dob=date(1985, 6, 7),
        member_id=member_id,
        data_source=DataSourceType.SYNTHETIC_DEMO,
    )


class TestFixtureClientLoadsEachOutcomeKind:
    def test_ok_fixture(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("CIGNA_OK_COMPLETE"))

        assert result.outcome == EligibilityOutcome.OK
        assert isinstance(result.raw_payload, dict)
        assert "benefitsInformation" in result.raw_payload

    def test_unsupported_fixture(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("DELTA_UNSUPPORTED"))

        assert result.outcome == EligibilityOutcome.UNSUPPORTED
        assert result.raw_payload is None

    def test_garbage_fixture_is_returned_unparsed(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("AETNA_GARBAGE"))

        assert result.outcome == EligibilityOutcome.GARBAGE
        assert isinstance(result.raw_payload, str)

    def test_transient_fixture(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("AMERITAS_TRANSIENT"))

        assert result.outcome == EligibilityOutcome.TRANSIENT
        assert result.raw_payload is None

    def test_rejected_fixture(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("GUARDIAN_REJECTED"))

        assert result.outcome == EligibilityOutcome.REJECTED
        assert isinstance(result.raw_payload, dict)
        assert result.raw_payload["errors"][0]["code"] == "72"


class TestFixtureClientMissingFixture:
    def test_missing_payer_fixture_raises(self) -> None:
        client = FixtureClient(FIXTURES_DIR)

        with pytest.raises(FileNotFoundError):
            client.check_eligibility(appointment_for("NO_SUCH_PAYER"))


class TestFixtureClientRoundTripsThroughValidator:
    """Confirms the saved fixtures and validator.extract_authoritative agree
    on shape — the same check the spec calls for against real Stedi mocks
    (section 9), run here against our saved stand-ins.
    """

    PROC = ["D7140"]

    def test_complete_active_fixture_extracts_cleanly(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("CIGNA_OK_COMPLETE"))
        assert isinstance(result.raw_payload, dict)
        benefit = extract_authoritative(result.raw_payload, self.PROC)

        assert benefit.active is True
        assert benefit.covered is True
        assert benefit.coinsurance_percent == Decimal("0.8")
        assert benefit.deductible_remaining == Decimal("50.0")
        assert benefit.annual_max_remaining == Decimal("1000.0")

    def test_incomplete_fixture_leaves_coinsurance_and_annual_max_unknown(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("METLIFE_INCOMPLETE"))
        assert isinstance(result.raw_payload, dict)
        benefit = extract_authoritative(result.raw_payload, self.PROC)

        assert benefit.active is True
        assert benefit.coinsurance_percent is None
        assert benefit.annual_max_remaining is None

    def test_inactive_fixture_extracts_active_false(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("UNITED_INACTIVE"))
        assert isinstance(result.raw_payload, dict)
        benefit = extract_authoritative(result.raw_payload, self.PROC)

        assert benefit.active is False

    def test_non_covered_fixture_extracts_covered_false(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("ANTHEM_NONCOVERED"))
        assert isinstance(result.raw_payload, dict)
        benefit = extract_authoritative(result.raw_payload, self.PROC)

        assert benefit.active is True
        assert benefit.covered is False

    def test_ambiguous_coverage_fixture_leaves_covered_unknown(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("AETNA_AMBIGUOUS_COVERAGE"))
        assert isinstance(result.raw_payload, dict)
        benefit = extract_authoritative(result.raw_payload, self.PROC)

        assert benefit.active is True
        assert benefit.covered is None

    def test_conflicting_fixture_raises_on_extraction(self) -> None:
        client = FixtureClient(FIXTURES_DIR)
        result = client.check_eligibility(appointment_for("CONFLICTING_PAYER"))
        assert isinstance(result.raw_payload, dict)

        with pytest.raises(ConflictingPayerDataError):
            extract_authoritative(result.raw_payload, self.PROC)


# --- StediEligibilityClient -------------------------------------------------
#
# All tests below use FakeHttpClient/FakeHttpResponse — structural fakes that
# satisfy payer_client.HttpClient/HttpResponse without importing httpx or
# touching a socket. conftest.block_network would fail this file if any test
# did open one.


class FakeHttpResponse:
    def __init__(
        self, status_code: int, content: bytes = b"", headers: Mapping[str, str] | None = None
    ):
        self.status_code = status_code
        self.content = content
        self.headers: Mapping[str, str] = headers or {}


class FakeTimeoutError(Exception):
    """Name deliberately contains 'Timeout' — matches how StediEligibilityClient
    distinguishes a timeout from a generic connection failure without
    importing httpx's exception hierarchy directly.
    """


class FakeConnectionError(Exception):
    pass


class FakeHttpClient:
    """Returns (or raises) one canned item per call, in order."""

    def __init__(self, responses: list[FakeHttpResponse | Exception]):
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def post(
        self, url: str, *, json: dict[str, Any], headers: dict[str, str], timeout: float
    ) -> HttpResponse:
        self.calls.append({"url": url, "json": json, "headers": dict(headers), "timeout": timeout})
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _client(
    responses: list[FakeHttpResponse | Exception],
    *,
    api_key: str = "test-key-abc123",
    max_retries: int = 2,
    max_response_bytes: int = 1_000_000,
) -> tuple[StediEligibilityClient, FakeHttpClient]:
    http = FakeHttpClient(responses)
    sleeps: list[float] = []
    client = StediEligibilityClient(
        http_client=http,
        api_key=api_key,
        clinic_npi="1999999984",
        clinic_name="Synthetic Oral Surgery",
        max_retries=max_retries,
        max_response_bytes=max_response_bytes,
        sleep_fn=sleeps.append,
    )
    client.sleeps = sleeps  # type: ignore[attr-defined]
    return client, http


def _ok_body(statuses: list[dict[str, Any]]) -> bytes:
    import json as _json

    return _json.dumps({"plans": [{"benefits": {"statuses": statuses}}]}).encode()


def _active_body() -> bytes:
    return _ok_body([{"status": "ACTIVE_COVERAGE"}])


def _errors_body(code: str, description: str) -> bytes:
    import json as _json

    return _json.dumps({"errors": [{"code": code, "description": description}]}).encode()


def _multi_errors_body(*codes: str) -> bytes:
    import json as _json

    return _json.dumps({"errors": [{"code": c, "description": "x"} for c in codes]}).encode()


def _full_log_text(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(
        record.getMessage() + str(getattr(record, "__dict__", {})) for record in caplog.records
    )


class TestConstruction:
    def test_rejects_empty_api_key(self) -> None:
        with pytest.raises(ValueError):
            StediEligibilityClient(
                http_client=FakeHttpClient([]),
                api_key="",
                clinic_npi="1999999984",
                clinic_name="Clinic",
            )

    def test_default_base_url_matches_documented_endpoint(self) -> None:
        assert DEFAULT_STEDI_BASE_URL == "https://healthcare.us.stedi.com/2026-06-01/eligibility-check"


class TestSuccessfulResponses:
    def test_active_coverage_translates_to_legacy_shape(self) -> None:
        client, http = _client(
            [FakeHttpResponse(200, content=_active_body())]
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert result.raw_payload == {"benefitsInformation": [{"code": "1"}]}
        assert len(http.calls) == 1

    def test_inactive_translates_to_code_6(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=_ok_body([{"status": "INACTIVE"}]))])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert result.raw_payload == {"benefitsInformation": [{"code": "6"}]}

    def test_active_result_round_trips_through_validator_without_confirming_coverage(
        self,
    ) -> None:
        """Requirement: do not silently treat unknown/missing coverage as
        confirmed. Active-only data (no procedure-level signal from the new
        API — see payer_client._translate_to_legacy_shape) must leave
        `covered` as None, not True, so the case still routes to phone.
        """
        client, _ = _client([FakeHttpResponse(200, content=_active_body())])
        result = client.check_eligibility(appointment_for("AMTAS00425"))
        assert isinstance(result.raw_payload, dict)

        benefit = extract_authoritative(result.raw_payload, ["D7140"])
        assert benefit.active is True
        assert benefit.covered is None
        assert benefit.coinsurance_percent is None
        assert benefit.deductible_remaining is None
        assert benefit.annual_max_remaining is None


class TestSubscriberRejection:
    def test_aaa_72_invalid_subscriber_id_is_rejected(self) -> None:
        body = _errors_body("72", "Invalid subscriber ID")
        client, http = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST", member_id="UHCAAA72"))

        assert result.outcome == EligibilityOutcome.REJECTED
        assert len(http.calls) == 1  # no retry on a definitive rejection

    def test_aaa_75_subscriber_not_found_is_rejected(self) -> None:
        body = _errors_body("75", "Subscriber not found")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST", member_id="UHCAAA75"))

        assert result.outcome == EligibilityOutcome.REJECTED

    def test_aaa_73_invalid_subscriber_name_is_rejected(self) -> None:
        body = _errors_body("73", "Invalid subscriber name")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST", member_id="UHCAAA73"))

        assert result.outcome == EligibilityOutcome.REJECTED

    def test_aaa_42_payer_unreachable_is_transient_not_rejected(self) -> None:
        """A payer-unreachable AAA code must NOT block phone fallback the
        way a subscriber-identity rejection does (agent.py's guard keys
        specifically on EligibilityOutcome.REJECTED).
        """
        body = _errors_body("42", "Unable to respond")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST", member_id="UHCAAA42"))

        assert result.outcome == EligibilityOutcome.TRANSIENT


class TestAaaClassificationCorrection:
    """Regression tests for the safety correction to AAA classification:
    only an UNAMBIGUOUS subscriber-identity code (72/73/75) may produce
    REJECTED. A prior version of this logic defaulted any unrecognized AAA
    code to REJECTED, which would have incorrectly extended the "no phone
    after rejected subscriber lookup" rule to failures that say nothing
    about the subscriber's identity (provider errors, unknown codes).
    """

    def test_unknown_aaa_code_is_garbage_not_rejected(self) -> None:
        body = _errors_body("99", "Some undocumented AAA code")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_provider_identification_aaa_43_is_garbage_not_rejected(self) -> None:
        """AAA 43 (invalid/missing provider identification) is a problem
        with OUR request, not a subscriber-identity rejection — it must
        never block phone fallback.
        """
        body = _errors_body("43", "Invalid/missing provider identification")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST", member_id="UHCAAA43"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_mixed_subscriber_rejection_and_payer_unavailable_is_rejected(self) -> None:
        """Mixed codes are resolved deterministically: a definitive
        subscriber-identity rejection (75) wins over a merely-transient
        payer-unavailable code (42) present in the same response — the
        payer DID, among other things, say it could not find the
        subscriber, and nothing else in the same response can walk that
        back.
        """
        body = _multi_errors_body("75", "42")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.REJECTED

    def test_mixed_payer_unavailable_and_provider_code_is_garbage_not_transient(self) -> None:
        """A mix that is NOT purely the payer-unavailable set must not be
        upgraded to TRANSIENT just because one of the codes is in it —
        only an exact, pure match counts as "the payer was simply
        unavailable."
        """
        body = _multi_errors_body("42", "43")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_two_unknown_codes_together_is_garbage_not_rejected(self) -> None:
        body = _multi_errors_body("91", "92")
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_malformed_error_entries_with_no_code_field_is_garbage(self) -> None:
        body = b'{"errors": [{"description": "no code here"}]}'
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_malformed_error_entries_all_non_dict_is_garbage(self) -> None:
        body = b'{"errors": ["not-a-dict", 123]}'
        client, _ = _client([FakeHttpResponse(200, content=body)])

        result = client.check_eligibility(appointment_for("UHC_TEST"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_rejected_outcome_still_blocks_phone_fallback_guard(self) -> None:
        """End-to-end confirmation that the narrowed REJECTED classification
        still trips agent.py's existing guard — the safety rule itself is
        unchanged, only which AAA codes are allowed to trigger it.
        """
        from coverage_agent.agent import CaseState, check_tool_call_guard
        from coverage_agent.models import ToolName

        body = _errors_body("75", "Subscriber not found")
        client, _ = _client([FakeHttpResponse(200, content=body)])
        result = client.check_eligibility(appointment_for("UHC_TEST"))
        assert result.outcome == EligibilityOutcome.REJECTED

        state = CaseState(eligibility_attempted=True, eligibility_outcome=result.outcome)
        violation = check_tool_call_guard(ToolName.PHONE_INSURER, {}, state)
        assert violation == "phone_after_rejected_lookup"

    def test_garbage_outcome_does_not_block_phone_fallback_guard(self) -> None:
        """The flip side: a provider-related/unknown-code GARBAGE outcome
        must NOT trip the same guard — phone fallback stays legal exactly
        because this isn't a confirmed subscriber-identity rejection.
        """
        from coverage_agent.agent import CaseState, check_tool_call_guard
        from coverage_agent.models import ToolName

        body = _errors_body("43", "Invalid/missing provider identification")
        client, _ = _client([FakeHttpResponse(200, content=body)])
        result = client.check_eligibility(appointment_for("UHC_TEST"))
        assert result.outcome == EligibilityOutcome.GARBAGE

        state = CaseState(eligibility_attempted=True, eligibility_outcome=result.outcome)
        assert check_tool_call_guard(ToolName.PHONE_INSURER, {}, state) is None


class TestAuthFailure:
    def test_401_is_auth_failure_with_no_retry(self) -> None:
        client, http = _client([FakeHttpResponse(401)], max_retries=2)
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.AUTH_FAILURE
        assert len(http.calls) == 1

    def test_403_is_auth_failure(self) -> None:
        client, _ = _client([FakeHttpResponse(403)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.AUTH_FAILURE


class TestRateLimiting:
    def test_429_retries_then_rate_limited_after_exhausting_retries(self) -> None:
        client, http = _client(
            [FakeHttpResponse(429), FakeHttpResponse(429), FakeHttpResponse(429)], max_retries=2
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.RATE_LIMITED
        assert len(http.calls) == 3
        assert len(client.sleeps) == 2  # type: ignore[attr-defined]

    def test_429_then_success_recovers(self) -> None:
        client, http = _client(
            [FakeHttpResponse(429), FakeHttpResponse(200, content=_active_body())]
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert len(http.calls) == 2


class TestTimeoutsAndTransientErrors:
    def test_timeout_exhausts_retries_returns_timeout_outcome(self) -> None:
        client, http = _client(
            [FakeTimeoutError("deadline exceeded")] * 3, max_retries=2
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.TIMEOUT
        assert len(http.calls) == 3

    def test_connection_error_exhausts_retries_returns_transient(self) -> None:
        client, http = _client(
            [FakeConnectionError("connection reset")] * 3, max_retries=2
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.TRANSIENT
        assert len(http.calls) == 3

    def test_5xx_retries_then_succeeds(self) -> None:
        client, http = _client(
            [FakeHttpResponse(503), FakeHttpResponse(200, content=_active_body())]
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert len(http.calls) == 2


class TestMalformedResponses:
    def test_invalid_json_body_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=b"not valid json{")])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE
        assert isinstance(result.raw_payload, str)

    def test_json_body_missing_plans_and_errors_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=b"{}")])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_json_array_instead_of_object_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=b"[1, 2, 3]")])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_400_bad_request_is_garbage_with_no_retry(self) -> None:
        client, http = _client([FakeHttpResponse(400)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE
        assert len(http.calls) == 1

    def test_unrecognized_2xx_status_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(204)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_errors_field_present_but_not_a_list_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=b'{"errors": "not-a-list"}')])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_plan_entry_that_is_not_a_dict_is_garbage(self) -> None:
        client, _ = _client([FakeHttpResponse(200, content=b'{"plans": ["not-a-dict"]}')])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_plan_with_non_list_statuses_is_ok_with_no_benefit_lines(self) -> None:
        """A plan whose benefits.statuses isn't a list is skipped, not
        fatal — other plans (or an empty result) still return OK with an
        empty benefitsInformation array, which extract_authoritative treats
        as entirely unknown (never silently confirmed).
        """
        body = b'{"plans": [{"benefits": {"statuses": "not-a-list"}}]}'
        client, _ = _client([FakeHttpResponse(200, content=body)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert result.raw_payload == {"benefitsInformation": []}

    def test_plan_with_missing_benefits_is_skipped_not_fatal(self) -> None:
        body = b'{"plans": [{"notBenefits": {}}]}'
        client, _ = _client([FakeHttpResponse(200, content=body)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert result.raw_payload == {"benefitsInformation": []}

    def test_status_entry_that_is_not_a_dict_is_skipped_not_fatal(self) -> None:
        body = b'{"plans": [{"benefits": {"statuses": ["not-a-dict", {"status": "INACTIVE"}]}}]}'
        client, _ = _client([FakeHttpResponse(200, content=body)])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK
        assert result.raw_payload == {"benefitsInformation": [{"code": "6"}]}


class TestResponseSizeLimit:
    def test_oversized_content_length_header_is_garbage_without_parsing(self) -> None:
        client, _ = _client(
            [FakeHttpResponse(200, content=b"{}", headers={"content-length": "99999999"})],
            max_response_bytes=1000,
        )
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_oversized_actual_content_without_header_is_garbage(self) -> None:
        big_body = _active_body() + b" " * 5000
        client, _ = _client([FakeHttpResponse(200, content=big_body)], max_response_bytes=1000)
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.GARBAGE

    def test_non_numeric_content_length_header_is_ignored_not_fatal(self) -> None:
        response = FakeHttpResponse(
            200, content=_active_body(), headers={"content-length": "not-a-number"}
        )
        client, _ = _client([response])
        result = client.check_eligibility(appointment_for("AMTAS00425"))

        assert result.outcome == EligibilityOutcome.OK


class TestRequestConstruction:
    def test_request_body_has_documented_fields_and_dental_service_type(self) -> None:
        client, http = _client([FakeHttpResponse(200, content=_active_body())])
        client.check_eligibility(appointment_for("AMTAS00425", member_id="007007007"))

        body = http.calls[0]["json"]
        assert body["payerId"] == "AMTAS00425"
        assert body["provider"]["npi"] == "1999999984"
        assert body["subscriber"]["memberId"] == "007007007"
        assert body["encounter"]["services"] == [{"value": "35", "system": "STC"}]

    def test_api_key_sent_only_in_header_not_in_body(self) -> None:
        client, http = _client(
            [FakeHttpResponse(200, content=_active_body())],
            api_key="super-secret-key-999",
        )
        client.check_eligibility(appointment_for("AMTAS00425"))

        call = http.calls[0]
        assert call["headers"]["Authorization"] == "super-secret-key-999"
        assert "super-secret-key-999" not in str(call["json"])


class TestNoSecretOrPhiLeaksIntoAuditLog:
    def test_api_key_and_phi_absent_from_log_records(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO, logger="coverage_agent.payer_client")
        client, _ = _client(
            [FakeHttpResponse(200, content=_active_body())],
            api_key="super-secret-key-999",
        )
        client.check_eligibility(appointment_for("AMTAS00425"))

        full_text = _full_log_text(caplog)
        assert "super-secret-key-999" not in full_text
        assert "Falcon Dent" not in full_text
        assert "007007007" not in full_text

    def test_retry_exhausted_warning_log_also_excludes_secrets(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING, logger="coverage_agent.payer_client")
        client, _ = _client(
            [FakeHttpResponse(429), FakeHttpResponse(429), FakeHttpResponse(429)],
            api_key="super-secret-key-999",
            max_retries=2,
        )
        result = client.check_eligibility(appointment_for("AMTAS00425", member_id="007007007"))

        assert result.outcome == EligibilityOutcome.RATE_LIMITED
        assert caplog.records  # the warning branch actually fired
        full_text = _full_log_text(caplog)
        assert "super-secret-key-999" not in full_text
        assert "007007007" not in full_text


class _FakeStreamResponse:
    def __init__(
        self, status_code: int, headers: dict[str, str], chunks: list[bytes]
    ):
        self.status_code = status_code
        self.headers = headers
        self._chunks = chunks
        self.chunks_consumed = 0

    def iter_bytes(self) -> Any:
        for chunk in self._chunks:
            self.chunks_consumed += 1
            yield chunk


class _FakeStreamContextManager:
    def __init__(self, response: _FakeStreamResponse):
        self.response = response

    def __enter__(self) -> _FakeStreamResponse:
        return self.response

    def __exit__(self, *exc_info: object) -> None:
        return None


class _FakeStreamingHttpxClient:
    """Fake standing in for httpx.Client's .stream() context-manager API —
    HttpxClientAdapter.post() is implemented on top of .stream(), not
    .post(), specifically so it can bound how much of the body it reads.
    """

    def __init__(self, response_or_exc: _FakeStreamResponse | Exception):
        self._response_or_exc = response_or_exc
        self.calls: list[dict[str, Any]] = []

    def stream(
        self,
        method: str,
        url: str,
        *,
        json: dict[str, Any],
        headers: dict[str, str],
        timeout: float,
    ) -> _FakeStreamContextManager:
        self.calls.append(
            {"method": method, "url": url, "json": json, "headers": headers, "timeout": timeout}
        )
        if isinstance(self._response_or_exc, Exception):
            raise self._response_or_exc
        return _FakeStreamContextManager(self._response_or_exc)


class TestHttpxClientAdapter:
    """HttpxClientAdapter is production-only glue, exercised for real only
    by scripts/stedi_smoke_test.py (never run in pytest). Verified here with
    a fake standing in for httpx.Client's .stream() API, so this delegation
    and bounded-reading logic is still unit-tested without any real socket.
    """

    def test_delegates_to_wrapped_client_and_returns_its_response(self) -> None:
        response = _FakeStreamResponse(200, {"content-type": "application/json"}, [b"{}"])
        fake = _FakeStreamingHttpxClient(response)
        adapter = HttpxClientAdapter(fake)  # type: ignore[arg-type]

        result = adapter.post(
            "https://example.test/eligibility-check",
            json={"payerId": "X"},
            headers={"Authorization": "secret"},
            timeout=5.0,
        )

        assert result.status_code == 200
        assert result.content == b"{}"
        assert fake.calls == [
            {
                "method": "POST",
                "url": "https://example.test/eligibility-check",
                "json": {"payerId": "X"},
                "headers": {"Authorization": "secret"},
                "timeout": 5.0,
            }
        ]

    def test_small_response_within_cap_reads_every_chunk(self) -> None:
        response = _FakeStreamResponse(200, {}, [b"abc", b"def", b"ghi"])
        fake = _FakeStreamingHttpxClient(response)
        adapter = HttpxClientAdapter(fake, max_response_bytes=1000)  # type: ignore[arg-type]

        result = adapter.post("https://x", json={}, headers={}, timeout=1.0)

        assert result.content == b"abcdefghi"
        assert response.chunks_consumed == 3

    def test_oversized_response_stops_reading_early_and_exceeds_cap(self) -> None:
        """The whole point of streaming instead of httpx.Client.post():
        memory use is bounded by stopping consumption of the chunk
        generator as soon as the cap is crossed, not by reading everything
        and discarding it afterward.
        """
        chunks = [b"x" * 1000 for _ in range(10)]  # 10,000 bytes total
        response = _FakeStreamResponse(200, {}, chunks)
        fake = _FakeStreamingHttpxClient(response)
        adapter = HttpxClientAdapter(fake, max_response_bytes=1500)  # type: ignore[arg-type]

        result = adapter.post("https://x", json={}, headers={}, timeout=1.0)

        # Stops after the 2nd chunk (2000 > 1500 cap) — never pulls all 10.
        assert response.chunks_consumed == 2
        assert len(result.content) == 2000
        assert len(result.content) > 1500  # downstream size check still flags this

    def test_exception_from_stream_propagates_uncaught(self) -> None:
        """HttpxClientAdapter itself must not swallow transport exceptions —
        StediEligibilityClient._send_once is what classifies them into
        TIMEOUT/TRANSIENT outcomes; the adapter just has to let them through.
        """
        fake = _FakeStreamingHttpxClient(FakeTimeoutError("deadline exceeded"))
        adapter = HttpxClientAdapter(fake)  # type: ignore[arg-type]

        with pytest.raises(FakeTimeoutError):
            adapter.post("https://x", json={}, headers={}, timeout=1.0)


def test_eligibility_response_is_a_plain_data_holder() -> None:
    payload: dict[str, Any] = {"benefitsInformation": []}
    resp = EligibilityResponse(outcome=EligibilityOutcome.OK, raw_payload=payload)
    assert resp.outcome == EligibilityOutcome.OK
    assert resp.raw_payload == payload
