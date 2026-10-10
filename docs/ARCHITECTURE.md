# Coverage Agent — Architecture

Status: this is the **target production architecture** (§1 below) — the
scheduled, ECS Fargate + EventBridge pipeline running the live agent against
real Bedrock/Stedi/DynamoDB. **It has not been deployed.** The agent core
itself (§2.1) is built and tested (see `docs/IMPLEMENTATION_PLAN.md`'s
checkboxes for exactly which parts). What *is* deployed to AWS today is a much
smaller, separate thing: a read-only public demo (DynamoDB + Lambda/API Gateway
+ Amplify-hosted Next.js dashboard, covering 3 synthetic recorded cases) — see
`infra/README.md`. Don't confuse the two; the demo deployment satisfies none of
this document's §1 diagram.

## 1. System context

```
                         ┌─────────────────────────┐
  EventBridge Scheduler  │                          │
  (weekly, cron)  ───────▶   ECS Fargate task       │
                         │   (coverage-agent worker) │
                         │                          │
                         └───────────┬──────────────┘
                                     │
                 ┌───────────────────┼────────────────────┐
                 ▼                   ▼                     ▼
          Amazon Bedrock       Stedi eligibility      DynamoDB table
          (Claude, Converse    API (270/271, test       (case records,
           tool use)            mode for demo)           trace, status)
                 │                                         │
                 ▼                                         │
      Simulated insurer phone line                         │
      (in-process for MVP; Amazon Connect                  │
       placeholder for real telephony later)                │
                 │                                         │
                 ▼                                         ▼
         Mock practice-management system  ◀─── FastAPI read API ─── Next.js
         (write-back client w/ retries)        (cases, exceptions)   coordinator
                                                                      dashboard

  AWS Secrets Manager ── STEDI_API_KEY, AWS creds consumed by the ECS task
  CloudWatch ── logs + metrics + alarms for every component above
```

Two AWS services + one AI service satisfy the hackathon's "two AWS services, one
AI" requirement: **Bedrock** (AI) and **DynamoDB** are the required minimum;
**EventBridge Scheduler**, **ECS Fargate**, **Secrets Manager**, and **CloudWatch**
round out "runs without her" and production hygiene.

## 2. Components

### 2.1 Agent core (`backend/src/coverage_agent/`)
- `models.py` — Pydantic data contracts: `Appointment`, `PlanType`, `BenefitReading`,
  `AuthoritativeBenefit`, `ValidationResult`, `PatientPortion`, `CaseRecord`,
  `ToolCallRecord`, `EscalationReason`.
- `config.py` — typed settings loaded from environment (local dev) or Secrets
  Manager + environment (deployed), matching spec §8's variable table.
- `agent.py` — the per-case loop: ask the planner for the next tool, run it through
  the guard layer, repeat up to 8 turns, terminate on `write_record` or `escalate`.
  **This is where every safety rule in spec §10 is enforced in code** — the model
  proposes, code disposes.
- `planner.py` — `Planner` interface; `BedrockPlanner` (Bedrock Converse, tool use,
  model id from `BEDROCK_MODEL_ID`) and `OfflinePlanner` (deterministic script) both
  implement it, so `agent.py` is planner-agnostic.
- `payer_client.py` — `PayerClient` interface; `StediClient` (live 270/271 calls)
  and `FixtureClient` (saved JSON responses) both implement it. `--stedi-fault`
  wraps `StediClient` to substitute a garbage/timeout response after a real request
  is sent, for demo purposes only.
- `validator.py` — pulls authoritative fields out of a raw 271 (`benefitsInformation`
  codes `1`/`6`/`7`/`8`/`A`/`C`/`F`/`I`) or a rep-confirmed phone reading, and
  compares the model's `submit_coverage` claim field-by-field against it.
- `calculator.py` — the only place patient-portion dollar math happens. Pure
  functions, no model involvement, fully unit-testable.
- `followup.py` — maps an `EscalationReason` to a plain-language note + a checklist
  scoped to the unresolved fields only.
- `store.py` — `Store` interface; `DynamoDBStore` (table keyed on `appt_id`) and
  `LocalJSONStore` (no AWS needed) both implement it.
- `pm_client.py` + `pm_system/` — `PMClient` interface with retry/backoff for
  transient failures, plus an in-repo mock practice-management system to write to.
- `phone/` — `verifier.py` (dial → menu → hold → disclose → ask → read-back →
  reference number state machine, `run_phone_check` + `SimulatedPhoneClient`),
  `extraction.py` (turns rep speech/text into structured benefit fields via
  `FIELD_QUESTIONS`/`extract_benefit_value`), `simulated_line.py` (`CallScript`
  loaded from `fixtures/phone/`, `SimulatedInsurerLine`), `dialogue.py`
  (`Speaker`/`DialogueTurn` — structured transcript, kept separate from both
  the authoritative benefit data and audio), `speech.py` (Amazon Polly
  adapter — see below), `connect_line.py` (placeholder interface for real
  telephony — not implemented).

**Voice rendering (`phone/speech.py`) is strictly presentation.** It consumes
an already-complete `PhoneCheckResult.dialogue` and produces MP3 audio via
Amazon Polly (`us-west-2`, neural engine, voice `Matthew` for the agent,
`Joanna` for the insurer) — or, by default everywhere except an explicit
`--live` demo run, a `MockSpeechAdapter` that touches no network at all.
Audio is cached by (normalized text, voice, engine, region), in memory and
optionally on disk. Synthesis failure returns an error sentinel and never
raises into the caller, and critically is never on the path that decides a
case's outcome: `run_phone_check` and `agent.py` have no dependency on this
module whatsoever. The runnable demo is `backend/scripts/demo_phone_call.py`.
- `api/` — FastAPI app exposing read endpoints over case records/exceptions for the
  dashboard and for manual inspection during development.

### 2.2 Frontend (`frontend/`, Next.js + TypeScript) — built, deployed as a demo
A dashboard consuming the FastAPI read API: a case list and a per-case detail
view (eligibility outcome, phone transcript, tool-call trace, verified benefit
fields, a patient estimate only when one was computed, escalation + checklist
when flagged), plus `/demo` — a three-scenario step-by-step replay of real
recorded cases with Polly-narrated audio. No write paths from the frontend — it
is a review surface, not a way for a human to do the agent's last step. Deployed
as a static export on AWS Amplify Hosting against the read-only public-demo API
(`infra/README.md`) — not against a production FastAPI deployment, since that
doesn't exist yet.

### 2.3 Infrastructure (`infra/`, AWS CDK) — not built

The production pipeline below has not been built. `infra/` today contains a
separate, deployed public-demo stack instead — see `infra/README.md`.
- ECS Fargate service/task definition running the worker entry point.
- EventBridge Scheduler rule invoking the task weekly.
- DynamoDB table (`appt_id` partition key) with on-demand capacity.
- Secrets Manager secret for `STEDI_API_KEY`; task role scoped to read only that
  secret plus its own DynamoDB table and Bedrock `InvokeModel`/`Converse`.
- CloudWatch log group for the task, plus alarms on escalation rate and task
  failure.

## 3. Request/data flow for one case

1. Scheduler (or local CLI) starts a run over a batch of synthetic appointments.
2. Each appointment is routed to a plan type via the procedure-code rule table
   (spec §6); unrouted procedures escalate immediately.
3. `agent.py` asks the active `Planner` for the next tool call, passing only
   appointment id, payer, procedure, visit date (never PHI).
4. The guard layer in `agent.py` validates the proposed tool call is legal given
   case history (e.g., no `phone_insurer` before `check_eligibility`) before
   executing it.
5. Tool executes against its real/fixture backend; raw results are stored on the
   case, not shown to the model beyond what it needs to keep reasoning.
6. When the model calls `submit_coverage`, `validator.py` compares every claimed
   field to the authoritative source. Mismatch → case locked, only `escalate` legal
   from here.
7. When the model calls `write_record`, `calculator.py` computes the patient
   portion in code and `pm_client.py` writes the finished record; retries on
   transient PM failure, flags "enter manually" if the PM system is down.
8. `escalate` (model-chosen, guard-forced, or turn-limit-forced) produces an
   `EscalationReason` and a `followup.py` checklist.
9. The final `CaseRecord` (status, values, trace of tool calls, transcript if
   phoned) is persisted via `Store` and readable through the FastAPI API.

## 4. Safety-guard enforcement map

| Rule (spec §10) | Enforced in | Mechanism |
|---|---|---|
| Model never sees PHI | `agent.py` brief construction | Brief object only contains appt id/payer/procedure/date; tools resolve PHI internally |
| Every number read back, rep confirms | `phone/verifier.py` state machine | Read-back is a required state transition, not a model choice |
| Model never does arithmetic | `calculator.py` + `write_record` tool contract | `write_record` takes no amount parameter at all |
| No number written without a stand-behind source | `validator.py` + `agent.py` guard | Field-by-field compare; any mismatch blocks `write_record`, only `escalate` legal |
| Phone only after electronic tried, never after rejection, at most once | `agent.py` guard | Guard inspects case history before allowing `phone_insurer` |
| No terminal action in 8 turns → escalate | `agent.py` loop | Turn counter forces `escalate` |
| Model error → escalate, never crash | `agent.py` try/except around planner + tool execution | Any exception converts to an `EscalationReason` |

## 5. Configuration

Environment variables (local dev via `.env`; deployed via ECS task definition
reading Secrets Manager + plain env for non-secret values):

| Variable | Purpose |
|---|---|
| `STEDI_API_KEY` | Stedi test-mode key (Secrets Manager in deployed env) |
| `CLINIC_NPI`, `CLINIC_NAME` | Provider identity sent to Stedi |
| `PHONE_ONLY_PAYERS` | Comma list of payer IDs that skip electronic eligibility |
| `BEDROCK_MODEL_ID`, `AWS_REGION` | Bedrock model id and region |
| `TABLE_NAME` | DynamoDB table name (unset → `LocalJSONStore`) |
| `PM_URL` | Mock practice-management system base URL |

## 6. Deliberately deferred decisions
- CDK app language (Python vs. TypeScript) — decide in the infra phase; does not
  block backend development.
- Whether the Next.js dashboard talks directly to DynamoDB or only through FastAPI
  — default to FastAPI-only to keep one access-controlled surface.
- Real telephony vendor (Amazon Connect vs. other) — `connect_line.py` stays an
  unimplemented interface until the go/no-go spike described in spec §15.
