"""The per-case loop and the safety guards.

This is where every rule in CLAUDE.md's "Non-negotiable safety rules" is
enforced in code. The planner proposes a tool call; check_tool_call_guard
decides whether it is legal to execute given the case's history so far;
_execute runs it. A guard violation consumes a turn and the loop continues
(the planner gets another chance) — only a planner-level exception or an
unexpected error during tool execution ends the case immediately. Turning a
repeated guard violation into "just try again" rather than an instant
escalation is deliberate: it lets a well-behaved planner recover from its own
mistake, while the MAX_TURNS cap (spec rule 10) still bounds a planner that
never recovers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import ValidationError

from coverage_agent import followup
from coverage_agent.calculator import (
    CoverageInactiveError,
    IncompleteBenefitDataError,
    ProcedureNotCoveredError,
    calculate_patient_portion,
    synthetic_allowed_amount,
)
from coverage_agent.models import (
    Appointment,
    AuthoritativeBenefit,
    BenefitReading,
    CaseRecord,
    CaseStatus,
    DataSourceType,
    EligibilityOutcome,
    FieldMismatch,
    ModelBrief,
    PlanType,
    ToolCallRecord,
    ToolName,
)
from coverage_agent.payer_client import PayerClient
from coverage_agent.phone.verifier import PhoneClient
from coverage_agent.planner import CaseContext, PlannedToolCall, Planner
from coverage_agent.pm_client import PMClient
from coverage_agent.store import Store
from coverage_agent.validator import (
    ConflictingPayerDataError,
    MalformedPayerResponseError,
    compare_reading,
    extract_authoritative,
)

MAX_TURNS = 8


@dataclass
class CaseState:
    """Everything the guard needs to know about a case so far. Internal to
    agent.py's loop; exposed (not underscore-prefixed) because it is itself
    part of the auditable safety design — guard tests construct it directly.
    """

    plan_type: PlanType = PlanType.DENTAL
    eligibility_attempted: bool = False
    eligibility_outcome: EligibilityOutcome | None = None
    authoritative: AuthoritativeBenefit | None = None
    phone_attempts: int = 0
    phone_completed: bool = False
    # Set only on a failed phone attempt (mirrors the trace entry's own
    # "failure_code" — see _phone_insurer). This is the authoritative
    # upstream reason _resolve_escalation_code must use instead of
    # whatever string the model later supplies to escalate (Phase 5C
    # correction — a live model invented "unsupported_payer_phone_failed"
    # instead of echoing this exact value, silently losing the tailored
    # rep_refused checklist).
    phone_failure_code: str | None = None
    coverage_validated: bool = False
    model_reading: BenefitReading | None = None
    locked: bool = False
    disputed_fields: list[str] = field(default_factory=list)
    # Full payer-vs-model values behind disputed_fields (Phase 5B.1 — a
    # dashboard needs the actual values, not just field names, without
    # parsing them out of trace[].outcome_summary prose).
    mismatches: list[FieldMismatch] = field(default_factory=list)
    call_reference_number: str | None = None
    transcript: list[str] = field(default_factory=list)


class GuardRejection(Exception):
    """Raised internally when a tool call is not currently legal. Caught by
    the loop and converted into a non-terminal, turn-consuming rejection —
    never a crash, never a silent skip (CLAUDE.md rule 10).
    """

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass
class _StepResult:
    entry: dict[str, object]
    terminal_record: CaseRecord | None = None


def check_tool_call_guard(
    tool: ToolName, arguments: dict[str, object], state: CaseState
) -> str | None:
    """Return None if `tool` is currently legal given `state`, else a short
    violation code. This function is the literal enforcement of CLAUDE.md
    rules 5 and 6 (phone sequencing, write-after-validation) plus the
    structural "write_record takes no arguments at all" guarantee behind
    rule 1 — it has no knowledge of the model, only of case state.
    """
    if tool == ToolName.CHECK_ELIGIBILITY:
        return None

    if tool == ToolName.PHONE_INSURER:
        if not state.eligibility_attempted:
            return "phone_before_eligibility"
        if state.eligibility_outcome == EligibilityOutcome.REJECTED:
            return "phone_after_rejected_lookup"
        if state.phone_attempts >= 1:
            return "duplicate_phone_attempt"
        return None

    if tool == ToolName.SUBMIT_COVERAGE:
        if state.locked:
            return "case_locked"
        if state.authoritative is None:
            return "submit_coverage_without_source"
        return None

    if tool == ToolName.WRITE_RECORD:
        if state.locked:
            return "case_locked"
        if not state.coverage_validated:
            return "write_without_validated_coverage"
        if arguments:
            return "write_record_with_arguments"
        return None

    if tool == ToolName.ESCALATE:
        return None

    return "unknown_tool"


def _is_benefit_complete(benefit: AuthoritativeBenefit) -> bool:
    """A determinate inactive/non-covered result is complete on its own —
    payers often omit deductible/coinsurance lines once a plan is inactive,
    and that omission must not be mistaken for missing data that phone could
    resolve (spec section 9: phone is for incomplete *otherwise-active* data).

    covered is NOT treated as known-good by default: electronic data only
    counts as complete when covered is explicitly True (procedure-applicable
    confirmation — see validator.extract_authoritative) or explicitly False
    (confirmed exclusion). covered=None (unknown — the common case when a
    payer's response never names the specific procedure) is incomplete and
    must route to phone, never be treated as "probably fine."
    """
    if benefit.active is False:
        return True
    if benefit.covered is False:
        return True
    return (
        benefit.active is True
        and benefit.covered is True
        and benefit.coinsurance_percent is not None
        and benefit.deductible_remaining is not None
        and benefit.annual_max_remaining is not None
    )


def _resolve_escalation_code(model_code: str | None, state: CaseState) -> tuple[str, str | None]:
    """Decide the escalation code that actually gets persisted (Phase 5C
    correction for CLAUDE.md rule 9: a model-generated string must never
    override an authoritative upstream failure reason).

    Priority, independent of what the model said:
      1. A deterministic validator rejection (state.locked) -> "field_mismatch".
      2. A failed phone attempt (state.phone_failure_code) -> that exact
         upstream failure_reason (e.g. "rep_refused"), never the model's
         own paraphrase of it.
      3. A rejected electronic subscriber lookup -> "rejected_member".
    None of these three ever coexist in practice (each guard-blocks the
    others' preconditions), so there is no real priority conflict — the
    ordering just documents which check runs first.

    A code in followup.SYSTEM_ONLY_ESCALATION_CODES only ever arrives via
    run_case's own internal forced calls (turn limit, planner/agent
    exceptions) — never a real model choice — and is always used as-is,
    skipping every check above: overriding it with a stale phone/benefit
    fact from earlier in the case would misreport why the case actually
    ended.

    Absent any of the above, a model-supplied code that is in
    followup.KNOWN_ESCALATION_CODES is trusted (no stronger signal
    contradicts it); an unrecognized one fails closed to
    followup.UNRECOGNIZED_ESCALATION_CODE rather than being persisted
    as if it were a real, known reason (CLAUDE.md rule 9 again — no
    fuzzy/substring matching, no normalization, just an exact-match
    allowlist check).

    Returns (final_code, rejected_model_code) — the second element is set
    only when the model supplied a code that did not become the final
    one, so the caller can preserve it as context without it ever
    affecting the classification.
    """
    if model_code is not None and model_code in followup.SYSTEM_ONLY_ESCALATION_CODES:
        return model_code, None

    if state.locked:
        authoritative: str | None = "field_mismatch"
    elif state.phone_failure_code is not None:
        authoritative = state.phone_failure_code
    elif state.eligibility_outcome == EligibilityOutcome.REJECTED:
        authoritative = "rejected_member"
    else:
        authoritative = None

    if authoritative is not None:
        rejected = model_code if model_code is not None and model_code != authoritative else None
        return authoritative, rejected

    if model_code is None:
        return "planner_requested_escalation", None
    if model_code in followup.KNOWN_ESCALATION_CODES:
        return model_code, None
    return followup.UNRECOGNIZED_ESCALATION_CODE, model_code


def _calc_violation_code(exc: Exception) -> str:
    if isinstance(exc, CoverageInactiveError):
        return "coverage_inactive"
    if isinstance(exc, ProcedureNotCoveredError):
        return "non_covered"
    if isinstance(exc, IncompleteBenefitDataError):
        return "incomplete_benefit_data"
    return "write_record_error"


class CaseAgent:
    """Runs one appointment through the planner/tool loop with guards
    enforced. Constructed with interfaces only (Planner, PayerClient,
    PhoneClient, PMClient, Store), never concrete AWS/Stedi/HTTP clients, so
    it can be exercised in tests with fakes/fixtures exclusively.
    """

    def __init__(
        self,
        planner: Planner,
        payer_client: PayerClient,
        phone_client: PhoneClient,
        pm_client: PMClient,
        store: Store,
    ):
        self.planner = planner
        self.payer_client = payer_client
        self.phone_client = phone_client
        self.pm_client = pm_client
        self.store = store

    def run_case(self, appointment: Appointment) -> CaseRecord:
        """Run the full tool loop for one appointment and return its final
        CaseRecord (verified or flagged). Never raises — any planner error,
        guard violation, or unexpected tool failure is converted into an
        escalated CaseRecord instead of propagating.
        """
        state = CaseState()
        trace: list[ToolCallRecord] = []
        history: list[dict[str, object]] = []

        for turn in range(1, MAX_TURNS + 1):
            brief = ModelBrief.from_appointment(appointment)
            context = CaseContext(brief=brief, history=history)

            try:
                call = self.planner.next_action(context)
            except Exception as exc:
                return self._finish(
                    self._escalate(appointment, state, {"code": "planner_error", "note": str(exc)}),
                    trace,
                )

            valid_call = isinstance(call, PlannedToolCall) and isinstance(call.tool, ToolName)
            arguments = call.arguments if valid_call and isinstance(call.arguments, dict) else {}

            try:
                if not valid_call:
                    raise GuardRejection("unknown_tool")
                assert isinstance(call.tool, ToolName)  # see valid_call above; mypy only
                violation = check_tool_call_guard(call.tool, arguments, state)
                if violation is not None:
                    raise GuardRejection(violation)
                step = self._execute(call, appointment, state)
            except GuardRejection as rejection:
                if valid_call:
                    # valid_call already confirmed this via isinstance above;
                    # re-asserting here is purely for mypy (try/except flow
                    # narrowing doesn't carry across exception boundaries),
                    # not a new runtime check — PlannedToolCall.tool is
                    # ToolName | str precisely so a Planner (e.g.
                    # BedrockPlanner) can signal a malformed tool call by
                    # setting .tool to a non-ToolName string.
                    assert isinstance(call.tool, ToolName)
                    summary = f"{call.tool.value} -> guard_rejected ({rejection.code})"
                    trace.append(
                        ToolCallRecord(
                            tool=call.tool,
                            turn=turn,
                            outcome_summary=summary,
                            timestamp=datetime.now(UTC),
                        )
                    )
                    history.append(
                        {
                            "tool": call.tool.value,
                            "outcome": "guard_rejected",
                            "violation": rejection.code,
                        }
                    )
                else:
                    history.append(
                        {
                            "tool": "unknown",
                            "outcome": "guard_rejected",
                            "violation": rejection.code,
                        }
                    )
                continue
            except Exception as exc:
                return self._finish(
                    self._escalate(appointment, state, {"code": "agent_error", "note": str(exc)}),
                    trace,
                )

            # Reaching here means no GuardRejection was raised, which requires
            # valid_call to have been True (see the `if not valid_call: raise`
            # above) — so call.tool is guaranteed ToolName. Asserted for mypy
            # only, same as in the GuardRejection handler above.
            assert isinstance(call.tool, ToolName)
            trace.append(
                ToolCallRecord(
                    tool=call.tool,
                    turn=turn,
                    outcome_summary=str(step.entry["outcome_summary"]),
                    timestamp=datetime.now(UTC),
                )
            )
            history.append(step.entry)

            if step.terminal_record is not None:
                return self._finish(step.terminal_record, trace)

        final_code = "field_mismatch" if state.locked else "turn_limit_exceeded"
        return self._finish(self._escalate(appointment, state, {"code": final_code}), trace)

    def _finish(self, record: CaseRecord, trace: list[ToolCallRecord]) -> CaseRecord:
        # Persisting here (not inside _write_record/_escalate) is
        # deliberate: record.trace is only attached at this point, and
        # every terminal-record call site in run_case already routes
        # through _finish, so this is the one place a record is both
        # fully built AND persisted exactly once (FR-19 — every case
        # record persists its full tool-call trace).
        record.trace = trace
        record.updated_at = datetime.now(UTC)
        record.planner_source = self.planner.source_label
        self.store.put(record)
        return record

    def _execute(
        self, call: PlannedToolCall, appointment: Appointment, state: CaseState
    ) -> _StepResult:
        # Only ever called from run_case after check_tool_call_guard has
        # already required isinstance(call.tool, ToolName) — asserted here
        # for mypy only (ToolName | str exists so a Planner can signal a
        # malformed tool call; _execute is never reached for one).
        assert isinstance(call.tool, ToolName)
        tool = call.tool

        if tool == ToolName.CHECK_ELIGIBILITY:
            return _StepResult(entry=self._check_eligibility(appointment, state))

        if tool == ToolName.PHONE_INSURER:
            return _StepResult(entry=self._phone_insurer(appointment, state))

        if tool == ToolName.SUBMIT_COVERAGE:
            arguments = call.arguments if isinstance(call.arguments, dict) else {}
            return _StepResult(entry=self._submit_coverage(arguments, state))

        if tool == ToolName.WRITE_RECORD:
            record = self._write_record(appointment, state)
            entry: dict[str, object] = {
                "tool": tool.value,
                "outcome": "written",
                "outcome_summary": "write_record -> verified and written",
            }
            return _StepResult(entry=entry, terminal_record=record)

        if tool == ToolName.ESCALATE:
            arguments = call.arguments if isinstance(call.arguments, dict) else {}
            record = self._escalate(appointment, state, arguments)
            assert record.escalation is not None
            entry = {
                "tool": tool.value,
                "outcome": "escalated",
                "outcome_summary": f"escalate -> {record.escalation.code}",
            }
            return _StepResult(entry=entry, terminal_record=record)

        raise GuardRejection("unknown_tool")

    def _check_eligibility(self, appointment: Appointment, state: CaseState) -> dict[str, object]:
        response = self.payer_client.check_eligibility(appointment)
        state.eligibility_attempted = True
        state.eligibility_outcome = response.outcome

        entry: dict[str, object] = {
            "tool": ToolName.CHECK_ELIGIBILITY.value,
            "outcome": response.outcome.value,
        }

        if response.outcome == EligibilityOutcome.OK:
            try:
                benefit = extract_authoritative(
                    response.raw_payload,  # type: ignore[arg-type]
                    appointment.procedure_codes,
                )
            except (MalformedPayerResponseError, ConflictingPayerDataError):
                state.eligibility_outcome = EligibilityOutcome.GARBAGE
                entry["outcome"] = EligibilityOutcome.GARBAGE.value
                entry["complete"] = False
            else:
                state.authoritative = benefit
                entry["complete"] = _is_benefit_complete(benefit)
                entry["benefit"] = benefit.model_dump(exclude={"source", "verified_allowed_amount"})
        else:
            entry["complete"] = False

        entry["outcome_summary"] = f"check_eligibility -> {entry['outcome']}"
        return entry

    def _phone_insurer(self, appointment: Appointment, state: CaseState) -> dict[str, object]:
        brief = ModelBrief.from_appointment(appointment)
        state.phone_attempts += 1
        result = self.phone_client.verify(brief)
        state.transcript = result.transcript
        # Captured even on failure: a dropped/refused call can still have
        # gotten a reference number, and it's never a verified financial
        # value — safe to preserve for the coordinator's follow-up either way.
        if result.call_reference_number:
            state.call_reference_number = result.call_reference_number

        entry: dict[str, object]
        if result.success and result.benefit is not None:
            state.authoritative = result.benefit
            state.phone_completed = True
            entry = {
                "tool": ToolName.PHONE_INSURER.value,
                "outcome": "ok",
                "benefit": result.benefit.model_dump(exclude={"source", "verified_allowed_amount"}),
            }
        else:
            failure_code = result.failure_reason or "phone_failed"
            state.phone_failure_code = failure_code
            entry = {
                "tool": ToolName.PHONE_INSURER.value,
                "outcome": "failed",
                "failure_code": failure_code,
            }

        entry["outcome_summary"] = f"phone_insurer -> {entry['outcome']}"
        return entry

    def _submit_coverage(self, arguments: dict[str, object], state: CaseState) -> dict[str, object]:
        try:
            model_reading = BenefitReading(**arguments)  # type: ignore[arg-type]
        except (ValidationError, TypeError) as exc:
            raise GuardRejection("malformed_submit_coverage_arguments") from exc

        assert state.authoritative is not None  # guaranteed by check_tool_call_guard
        result = compare_reading(model_reading, state.authoritative)

        if result.accepted:
            state.coverage_validated = True
            state.model_reading = model_reading
            return {
                "tool": ToolName.SUBMIT_COVERAGE.value,
                "outcome": "accepted",
                "outcome_summary": "submit_coverage -> accepted",
            }

        state.locked = True
        state.disputed_fields = [m.field for m in result.mismatches]
        state.mismatches = result.mismatches
        details = ", ".join(
            f"{m.field}: payer={m.payer_value} model={m.model_value}" for m in result.mismatches
        )
        return {
            "tool": ToolName.SUBMIT_COVERAGE.value,
            "outcome": "rejected",
            "outcome_summary": f"submit_coverage -> REJECTED {details}",
        }

    def _write_record(self, appointment: Appointment, state: CaseState) -> CaseRecord:
        assert state.authoritative is not None  # guaranteed by check_tool_call_guard

        # Safety gate: synthetic_allowed_amount() is legal ONLY for a case
        # explicitly marked SYNTHETIC_DEMO at intake (Appointment.data_source
        # — immutable, never touched by the model). A REAL_SOURCE case must
        # have an independently verified allowed amount already on the
        # authoritative benefit; without one, it escalates with no estimate
        # and no write-back, rather than silently reusing the demo shortcut.
        is_synthetic_estimate: bool
        if appointment.data_source == DataSourceType.SYNTHETIC_DEMO:
            billed_fee = Decimal(str(appointment.procedure_fee))
            allowed_amount = synthetic_allowed_amount(billed_fee)
            is_synthetic_estimate = True
        else:
            verified_allowed_amount = state.authoritative.verified_allowed_amount
            if verified_allowed_amount is None:
                raise GuardRejection("missing_verified_allowed_amount")
            allowed_amount = verified_allowed_amount
            is_synthetic_estimate = False

        try:
            portion = calculate_patient_portion(
                state.plan_type, state.authoritative, allowed_amount, is_synthetic_estimate
            )
        except (
            IncompleteBenefitDataError,
            CoverageInactiveError,
            ProcedureNotCoveredError,
        ) as exc:
            raise GuardRejection(_calc_violation_code(exc)) from exc

        record = CaseRecord(
            appt_id=appointment.appt_id,
            status=CaseStatus.VERIFIED,
            data_source=appointment.data_source,
            plan_type=state.plan_type,
            payer_id=appointment.payer_id,
            procedure_codes=appointment.procedure_codes,
            verified_benefit=state.authoritative,
            patient_portion=portion,
            call_reference_number=state.call_reference_number,
            transcript=state.transcript or None,
        )
        self.pm_client.write_record(record)
        # Set only after write_record returns without raising — this is
        # the actual persisted evidence a dashboard must read instead of
        # inferring write-back from status == VERIFIED.
        record.pm_write_back_completed = True
        return record

    def _escalate(
        self, appointment: Appointment, state: CaseState, arguments: dict[str, object]
    ) -> CaseRecord:
        code_raw = arguments.get("code")
        model_code = code_raw if isinstance(code_raw, str) else None
        code, rejected_model_code = _resolve_escalation_code(model_code, state)

        context: dict[str, object] = {}
        if code == "field_mismatch":
            context["disputed_fields"] = state.disputed_fields
            context["mismatches"] = state.mismatches
        for key in ("missing_fields", "note"):
            if key in arguments:
                context[key] = arguments[key]
        if rejected_model_code is not None:
            context["rejected_model_code"] = rejected_model_code

        reason = followup.build_checklist(code, context)
        record = CaseRecord(
            appt_id=appointment.appt_id,
            status=CaseStatus.FLAGGED,
            data_source=appointment.data_source,
            plan_type=state.plan_type,
            payer_id=appointment.payer_id,
            procedure_codes=appointment.procedure_codes,
            escalation=reason,
            call_reference_number=state.call_reference_number,
            transcript=state.transcript or None,
        )
        return record
