"""Electronic eligibility (Stedi 270/271) client interface.

Two implementations:
  - FixtureClient: loads saved JSON responses from fixtures/stedi/. Used by
    every offline test and by the OfflinePlanner demo path. Unchanged in
    behavior since Phase 1 (still keyed on payer_id, still returns the
    legacy benefitsInformation-array shape validator.extract_authoritative
    already parses) — only its parameter type changed, from ModelBrief to
    Appointment, because it must satisfy the same ABC as
    StediEligibilityClient below.
  - StediEligibilityClient: live calls to Stedi's redesigned JSON Real-Time
    Eligibility Check API (Phase 3). Confirmed against Stedi's current
    official docs as of this writing:
      https://www.stedi.com/docs/healthcare/api-reference/post-eligibility-check
      https://www.stedi.com/docs/healthcare/send-eligibility-checks
      https://www.stedi.com/docs/healthcare/api-reference/mock-requests-eligibility-checks
      https://www.stedi.com/docs/healthcare/eligibility-troubleshooting
    This is a DIFFERENT endpoint/shape than docs/IMPLEMENTATION_PLAN.md's
    original Phase 3 sketch assumed (that sketch named the older, now
    documented-"Legacy", endpoint). See the module-level comment above
    _translate_to_legacy_shape for exactly what is and is not mapped, and
    the final Phase 3 report for the specific fields that remain unverified
    against a real sandbox response.

Why check_eligibility takes the full Appointment (PHI included) rather than
ModelBrief: a real 270 request requires the subscriber's name/DOB/member ID
and the provider's NPI, none of which ModelBrief carries (by design — the
model must never see them). This matches CLAUDE.md's framing: tools resolve
PHI internally; only the model-facing brief is PHI-free. agent.py already
has the full Appointment in scope at the one call site.

docs/IMPLEMENTATION_PLAN.md Phase 1 (FixtureClient) and Phase 3
(StediEligibilityClient).
"""

from __future__ import annotations

import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

import httpx

from coverage_agent.models import Appointment, EligibilityOutcome

logger = logging.getLogger(__name__)

# Confirmed current (2026) endpoint for Stedi's redesigned JSON Real-Time
# Eligibility Check API — see module docstring for the docs pages this was
# verified against. NOT the older "Legacy" endpoint named in
# docs/IMPLEMENTATION_PLAN.md's original Phase 3 sketch.
DEFAULT_STEDI_BASE_URL = "https://healthcare.us.stedi.com/2026-06-01/eligibility-check"

# Dental checks support only service type code 35 (Stedi docs: "For dental
# checks, only service type code 35 is supported").
DENTAL_SERVICE_TYPE_CODE = "35"

# AAA reject-reason codes confirmed (Stedi's AAA-errors docs) to mean the
# payer could not resolve the subscriber's identity at all — our existing
# safety rule ("no phone fallback after rejected subscriber lookup",
# agent.py's check_tool_call_guard) is keyed on exactly this class of
# failure, because calling the insurer with the same bad identity data is
# unlikely to help and burns the case's one phone attempt.
_SUBSCRIBER_REJECTION_AAA_CODES = frozenset({"72", "73", "75"})

# AAA codes confirmed to mean a payer-side/transport condition rather than a
# definitive subscriber-identity rejection (e.g. "42" = payer unreachable at
# this time) — these should NOT block phone fallback, since phone is exactly
# the right recovery path when electronic lookup could not even complete.
# This set is intentionally narrow: only a code set that is EXACTLY this
# (nothing else mixed in, nothing unrecognized) counts. "43" (invalid/missing
# provider identification — a problem with OUR request, not the subscriber
# or the payer's availability) is deliberately NOT in this set, and is NOT a
# subscriber-identity rejection either — see _classify_aaa_codes below for
# where it (and any other/unknown/mixed code) actually lands.
_PAYER_UNAVAILABLE_AAA_CODES = frozenset({"42"})

_DEFAULT_TIMEOUT_SECONDS = 10.0
_DEFAULT_MAX_RETRIES = 2
_DEFAULT_MAX_RESPONSE_BYTES = 1_000_000
_DEFAULT_BACKOFF_SECONDS = 0.5


class EligibilityResponse:
    """Raw result of a check_eligibility call.

    raw_payload is either a legacy-271-shaped dict (benefitsInformation
    array) that validator.extract_authoritative can parse directly, a plain
    string (unparsed/garbage payload, kept only for audit/debugging), or
    None (no payload applicable — UNSUPPORTED/TRANSIENT/REJECTED/etc.).

    http_status and schema_shape are purely diagnostic (never read by
    agent.py's guard logic or by validator.py) — they exist so a smoke test
    or audit trail can report, without a second request, what actually came
    back over the wire: the raw HTTP status, and whether the parsed JSON
    body had the shape the current schema predicts ("plans", "errors",
    "empty_or_missing", "non_dict") versus never got that far at all
    ("invalid_json", "no_body" for statuses like 401/429/5xx/400 where no
    body classification was attempted).
    """

    def __init__(
        self,
        outcome: EligibilityOutcome,
        raw_payload: dict[str, Any] | str | None,
        *,
        http_status: int | None = None,
        schema_shape: str | None = None,
    ):
        self.outcome = outcome
        self.raw_payload = raw_payload
        self.http_status = http_status
        self.schema_shape = schema_shape


class PayerClient(ABC):
    """Interface both StediEligibilityClient and FixtureClient implement."""

    @abstractmethod
    def check_eligibility(self, appointment: Appointment) -> EligibilityResponse:
        raise NotImplementedError


class FixtureClient(PayerClient):
    def __init__(self, fixtures_dir: str):
        self.fixtures_dir = fixtures_dir

    def check_eligibility(self, appointment: Appointment) -> EligibilityResponse:
        path = Path(self.fixtures_dir) / f"{appointment.payer_id}.json"
        if not path.exists():
            raise FileNotFoundError(
                f"No Stedi fixture for payer_id={appointment.payer_id!r} at {path}"
            )
        data = json.loads(path.read_text())
        return EligibilityResponse(
            outcome=EligibilityOutcome(data["outcome"]), raw_payload=data.get("payload")
        )


class HttpResponse(Protocol):
    """Structural shape StediEligibilityClient needs from an HTTP response.
    Declared as read-only properties (not plain mutable attributes) so both
    httpx.Response (whose .content/.headers are read-only properties) and a
    test's plain fake object (whose attributes are read-write) satisfy this
    Protocol — a mutable-attribute Protocol member only matches another
    mutable attribute of the exact same type, which httpx.Response can
    never satisfy.
    """

    @property
    def status_code(self) -> int: ...
    @property
    def headers(self) -> Mapping[str, str]: ...
    @property
    def content(self) -> bytes: ...


class HttpClient(Protocol):
    """Narrow shape StediEligibilityClient needs from an HTTP client.
    Injected so offline tests construct a plain fake and never touch a real
    socket. httpx.Client's actual .post() signature is far wider (many
    optional params, overload-heavy stubs) than mypy --strict can match
    structurally against this Protocol, so production code goes through
    HttpxClientAdapter below rather than passing an httpx.Client directly.
    """

    def post(
        self, url: str, *, json: dict[str, Any], headers: dict[str, str], timeout: float
    ) -> HttpResponse: ...


class _BufferedResponse:
    """Plain, already-materialized stand-in for httpx.Response, built by
    HttpxClientAdapter from a bounded streaming read. Satisfies HttpResponse
    structurally (same as FakeHttpResponse in the test suite).
    """

    def __init__(self, status_code: int, headers: Mapping[str, str], content: bytes):
        self.status_code = status_code
        self.headers = headers
        self.content = content


class HttpxClientAdapter:
    """Production HttpClient: wraps a real httpx.Client down to the exact
    narrow shape StediEligibilityClient depends on.

    Uses a STREAMING request rather than httpx.Client.post()'s default
    buffer-the-whole-body behavior, and stops reading as soon as the body
    exceeds max_response_bytes. httpx.Client.post() returns only after the
    entire response has already been read into memory — at that point, a
    byte-count check on response.content is too late to bound memory use
    against a server that lies about (or omits) Content-Length and sends an
    arbitrarily large body. Capping the read itself, not just the count
    afterward, is what actually bounds memory regardless of what the server
    claims or does. One byte beyond max_response_bytes is deliberately kept
    (not discarded) in the returned content, so StediEligibilityClient's own
    len(response.content) > max_response_bytes check downstream still
    correctly classifies this as oversized/GARBAGE — that check stays in
    place as defense-in-depth for any other HttpClient implementation that
    doesn't itself stream.
    """

    def __init__(self, client: httpx.Client, max_response_bytes: int = _DEFAULT_MAX_RESPONSE_BYTES):
        self._client = client
        self._max_response_bytes = max_response_bytes

    def post(
        self, url: str, *, json: dict[str, Any], headers: dict[str, str], timeout: float
    ) -> HttpResponse:
        cap = self._max_response_bytes
        with self._client.stream(
            "POST", url, json=json, headers=headers, timeout=timeout
        ) as response:
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                chunks.append(chunk)
                total += len(chunk)
                if total > cap:
                    break  # stop reading early — never buffer the full oversized body
            return _BufferedResponse(
                status_code=response.status_code,
                headers=dict(response.headers),
                content=b"".join(chunks),
            )


class _TransientHttpError(Exception):
    """Internal: raised by _send_once to signal a retriable failure (timeout,
    connection error, 429, 5xx) and caught by the retry loop in
    check_eligibility. Never escapes this module.
    """

    def __init__(self, outcome: EligibilityOutcome):
        self.outcome = outcome
        super().__init__(outcome.value)


def _redact_for_audit(appointment: Appointment) -> dict[str, object]:
    """What's safe to log about a check_eligibility attempt: no member_id, no
    patient name/DOB, no API key — only what CLAUDE.md already allows into
    ModelBrief, plus the fields an auditor actually needs to find the case.
    """
    return {
        "appt_id": appointment.appt_id,
        "payer_id": appointment.payer_id,
        "procedure_codes": appointment.procedure_codes,
    }


class StediEligibilityClient(PayerClient):
    """Live Stedi eligibility client (Phase 3).

    Depends only on the HttpClient protocol above — tests inject a fake,
    production code injects an httpx.Client. The API key is read once at
    construction (from Settings / the environment) and is never logged,
    printed, or included in any audit event or exception message.
    """

    def __init__(
        self,
        http_client: HttpClient,
        api_key: str,
        clinic_npi: str,
        clinic_name: str,
        base_url: str = DEFAULT_STEDI_BASE_URL,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        max_response_bytes: int = _DEFAULT_MAX_RESPONSE_BYTES,
        backoff_seconds: float = _DEFAULT_BACKOFF_SECONDS,
        sleep_fn: Callable[[float], None] = time.sleep,
        provider_name: dict[str, Any] | None = None,
        include_service_date: bool = True,
    ):
        if not api_key:
            raise ValueError("StediEligibilityClient requires a non-empty api_key")
        self._http = http_client
        self._api_key = api_key
        self._clinic_npi = clinic_npi
        self._clinic_name = clinic_name
        self._base_url = base_url
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._max_response_bytes = max_response_bytes
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep_fn
        # provider_name/include_service_date exist so a caller can match
        # Stedi's documented mock request byte-for-byte (the Ameritas mock
        # publishes a PERSON name {"person": {"firstName": "Plaque",
        # "lastName": "Penguin"}} for the provider, not an organization name,
        # and its published example omits encounter.dates.service entirely)
        # without changing the production default below, which sends the
        # configured clinic as an organization and always includes the
        # visit date. See scripts/stedi_smoke_test.py for the mock-matching
        # use of these two overrides.
        self._provider_name = provider_name
        self._include_service_date = include_service_date

    def check_eligibility(self, appointment: Appointment) -> EligibilityResponse:
        audit_base = _redact_for_audit(appointment)
        request_body = self._build_request(appointment)

        attempt = 0
        while True:
            attempt += 1
            try:
                response = self._send_once(request_body)
            except _TransientHttpError as exc:
                if attempt > self._max_retries:
                    logger.warning(
                        "stedi_eligibility_check_failed",
                        extra={**audit_base, "outcome": exc.outcome.value, "attempts": attempt},
                    )
                    return EligibilityResponse(outcome=exc.outcome, raw_payload=None)
                self._sleep(self._backoff_seconds * attempt)
                continue

            logger.info(
                "stedi_eligibility_check_completed",
                extra={**audit_base, "outcome": response.outcome.value, "attempts": attempt},
            )
            return response

    def _build_request(self, appointment: Appointment) -> dict[str, Any]:
        """Build the request body per Stedi's documented schema
        (re-verified against stedi.com/docs/healthcare/send-eligibility-checks
        and .../mock-requests-eligibility-checks): provider.name is either
        {"organization": "..."} or {"person": {"firstName", "lastName"}} —
        this defaults to organization (appropriate for a practice-level
        NPI) unless provider_name was supplied at construction to match a
        specific documented mock. encounter.services uses
        {"value": "35", "system": "STC"} for dental, confirmed unchanged.
        """
        provider_name = self._provider_name or {"organization": self._clinic_name}
        encounter: dict[str, Any] = {
            "services": [{"value": DENTAL_SERVICE_TYPE_CODE, "system": "STC"}]
        }
        if self._include_service_date:
            encounter["dates"] = {"service": appointment.visit_date.isoformat()}

        return {
            "payerId": appointment.payer_id,
            "provider": {
                "name": provider_name,
                "npi": self._clinic_npi,
            },
            "subscriber": {
                "memberId": appointment.member_id,
                "dateOfBirth": appointment.patient_dob.isoformat(),
                "name": _split_name(appointment.patient_name),
            },
            "encounter": encounter,
        }

    def _send_once(self, request_body: dict[str, Any]) -> EligibilityResponse:
        headers = {"Authorization": self._api_key, "Content-Type": "application/json"}
        try:
            response = self._http.post(
                self._base_url, json=request_body, headers=headers, timeout=self._timeout_seconds
            )
        except Exception as exc:
            if _is_timeout_error(exc):
                raise _TransientHttpError(EligibilityOutcome.TIMEOUT) from exc
            raise _TransientHttpError(EligibilityOutcome.TRANSIENT) from exc

        status = response.status_code

        if status in (401, 403):
            return EligibilityResponse(
                outcome=EligibilityOutcome.AUTH_FAILURE,
                raw_payload=None,
                http_status=status,
                schema_shape="no_body",
            )
        if status == 429:
            raise _TransientHttpError(EligibilityOutcome.RATE_LIMITED)
        if status >= 500:
            raise _TransientHttpError(EligibilityOutcome.TRANSIENT)
        if status == 400:
            return EligibilityResponse(
                outcome=EligibilityOutcome.GARBAGE,
                raw_payload=None,
                http_status=status,
                schema_shape="no_body",
            )
        if status != 200:
            return EligibilityResponse(
                outcome=EligibilityOutcome.GARBAGE,
                raw_payload=None,
                http_status=status,
                schema_shape="no_body",
            )

        content_length = response.headers.get("content-length") or response.headers.get(
            "Content-Length"
        )
        if content_length is not None:
            try:
                if int(content_length) > self._max_response_bytes:
                    return _garbage(None, http_status=status, schema_shape="oversized")
            except ValueError:
                pass
        if len(response.content) > self._max_response_bytes:
            return _garbage(None, http_status=status, schema_shape="oversized")

        try:
            body = json.loads(response.content)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return EligibilityResponse(
                outcome=EligibilityOutcome.GARBAGE,
                raw_payload=response.content.decode("utf-8", errors="replace")[:2000],
                http_status=status,
                schema_shape="invalid_json",
            )

        if not isinstance(body, dict):
            return _garbage(body, http_status=status, schema_shape="non_dict")

        return self._classify_body(body, http_status=status)

    def _classify_body(self, body: dict[str, Any], *, http_status: int) -> EligibilityResponse:
        errors = body.get("errors")
        plans = body.get("plans")

        if errors:
            if not isinstance(errors, list):
                return _garbage(body, http_status=http_status, schema_shape="errors_malformed")
            codes = {
                str(e.get("code"))
                for e in errors
                if isinstance(e, dict) and e.get("code") is not None
            }
            if not codes:
                return _garbage(body, http_status=http_status, schema_shape="empty_or_missing")
            outcome = _classify_aaa_codes(codes)
            if outcome == EligibilityOutcome.TRANSIENT:
                return EligibilityResponse(
                    outcome=outcome,
                    raw_payload=None,
                    http_status=http_status,
                    schema_shape="errors",
                )
            return EligibilityResponse(
                outcome=outcome,
                raw_payload={"errors": [{"code": c} for c in sorted(codes)]},
                http_status=http_status,
                schema_shape="errors",
            )

        if not isinstance(plans, list) or not plans:
            return _garbage(body, http_status=http_status, schema_shape="empty_or_missing")

        try:
            legacy_shaped = _translate_to_legacy_shape(plans)
        except (KeyError, TypeError, ValueError):
            return _garbage(body, http_status=http_status, schema_shape="plans")

        return EligibilityResponse(
            outcome=EligibilityOutcome.OK,
            raw_payload=legacy_shaped,
            http_status=http_status,
            schema_shape="plans",
        )


def _classify_aaa_codes(codes: set[str]) -> EligibilityOutcome:
    """Deterministic, conservative classification of a non-empty set of AAA
    reject-reason codes (CLAUDE.md rules 2/3/9: never guess, never default
    unknown data into a confirmed-sounding outcome).

    Subscriber-identity rejection is checked FIRST and wins over any other
    code present in a mixed response: it is the one unambiguous, documented
    signal our safety rule (no phone fallback after rejected subscriber
    lookup — CLAUDE.md rule 5 / agent.py's check_tool_call_guard) is keyed
    on, and if the payer says it could not resolve the subscriber at all,
    nothing else in the same response can walk that back.

    Everything else — a lone payer-unavailable code, a lone provider-
    identification code, an unrecognized code, or any mix that is not
    PURELY the payer-unavailable set — becomes GARBAGE. This is the fix for
    a prior version of this function that defaulted any unrecognized AAA
    code to REJECTED: that silently extended a rule meant for definitive
    subscriber-identity failures to codes that say nothing about the
    subscriber's identity at all (e.g. "43" invalid/missing provider
    identification is OUR request being wrong, not the subscriber being
    unresolvable) and would have incorrectly blocked phone fallback for
    them. GARBAGE does not block phone fallback and does not confirm
    anything — it is the conservative, never-silently-resolved default.
    """
    if codes & _SUBSCRIBER_REJECTION_AAA_CODES:
        return EligibilityOutcome.REJECTED
    if codes and codes <= _PAYER_UNAVAILABLE_AAA_CODES:
        return EligibilityOutcome.TRANSIENT
    return EligibilityOutcome.GARBAGE


def _garbage(
    body: object, *, http_status: int | None = None, schema_shape: str | None = None
) -> EligibilityResponse:
    raw = str(body)[:2000] if body is not None else None
    return EligibilityResponse(
        outcome=EligibilityOutcome.GARBAGE,
        raw_payload=raw,
        http_status=http_status,
        schema_shape=schema_shape,
    )


def _split_name(full_name: str) -> dict[str, Any]:
    parts = full_name.split(maxsplit=1)
    first = parts[0] if parts else full_name
    last = parts[1] if len(parts) > 1 else ""
    return {"person": {"firstName": first, "lastName": last}}


def _is_timeout_error(exc: Exception) -> bool:
    """Detect a timeout by exception class name rather than
    isinstance(exc, httpx.TimeoutException) — self._http is Protocol-typed
    (HttpClient), so a test's fake HTTP client can raise any exception type
    and still be classified correctly as long as it's named like the real
    thing. httpx's own TimeoutException subclasses are all named *Timeout*.
    """
    return "Timeout" in type(exc).__name__ or "timeout" in type(exc).__name__.lower()


# --- Translation: Stedi's redesigned eligibility-check response -> the
# legacy benefitsInformation-array shape validator.extract_authoritative
# already parses (Phase 1, unchanged and re-tested, not touched here).
#
# What IS mapped, with reasonable confidence from Stedi's current docs
# (see module docstring for the pages consulted):
#   - plans[].benefits.statuses[].status == "ACTIVE_COVERAGE" -> code "1"
#   - plans[].benefits.statuses[].status == "INACTIVE"        -> code "6"
#
# What is DELIBERATELY NOT mapped in this phase, and why — each of these is
# listed again in the Phase 3 report as an unresolved API assumption:
#   - coInsurance / deductible / outOfPocket amounts: the fetched docs show
#     field names (amount/percent/service/network) but not a confirmed
#     "remaining vs. total" qualifier equivalent to the legacy shape's
#     timeQualifierCode=="29". Mapping a wrong amount into
#     deductible_remaining/annual_max_remaining/coinsurance_percent would be
#     exactly the "model/payer data silently treated as something it isn't"
#     failure this project has zero tolerance for (CLAUDE.md). Leaving these
#     unmapped means extract_authoritative sees them as None (unknown), which
#     correctly routes an otherwise-active case to phone verification rather
#     than fabricating a dollar figure.
#   - covered (procedure-level coverage/exclusion): the new API's
#     nonCovered[].service and statuses[].service appear to be keyed by
#     service-type code (e.g. "35", general dental), not by the specific CDT
#     procedure code (e.g. "D7140") the rest of this codebase uses for
#     procedure-level matching. Without a confirmed CDT<->service-type
#     mapping, asserting procedure-level coverage from this field would be a
#     guess. Left unmapped -> covered stays None (unknown) -> validator's
#     existing conservative-by-design behavior routes to phone, never to a
#     silently-assumed "covered".
def _translate_to_legacy_shape(plans: list[Any]) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for plan in plans:
        if not isinstance(plan, dict):
            raise TypeError(f"Expected plan to be a dict, got {type(plan).__name__}")
        benefits = plan.get("benefits")
        if not isinstance(benefits, dict):
            continue
        statuses = benefits.get("statuses")
        if not isinstance(statuses, list):
            continue
        for status_entry in statuses:
            if not isinstance(status_entry, dict):
                continue
            status = status_entry.get("status")
            if status == "ACTIVE_COVERAGE":
                items.append({"code": "1"})
            elif status == "INACTIVE":
                items.append({"code": "6"})
            # Other status values are not currently documented with
            # confidence and are intentionally ignored rather than guessed.

    return {"benefitsInformation": items}
