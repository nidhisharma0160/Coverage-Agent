# Coverage Agent — Requirements

Derived from `docs/coverageagentSPEC.md` (v4). Nothing in this repository is built yet.
Every "Built" / "Done" / "tested" claim in the spec describes a *prior planning
assumption*, not current state. This document re-grounds the spec as requirements
for a from-scratch implementation.

## 1. Functional requirements

### 1.1 Case intake
- FR-1: The system ingests a list of upcoming appointments (synthetic data only) for
  "next week," each with appointment id, payer, procedure code(s), visit date, and
  the fields required to look up the patient (member id, name, DOB) — but those
  identifying fields must never be sent to the model (see NFR-Security below).
- FR-2: Each case is routed to the correct plan type (dental / medical / both) using
  the procedure-code rule table in spec §6. A procedure not in the table is flagged
  for the coordinator, not guessed.

### 1.2 Tiered eligibility verification
- FR-3: **Tier 1 — Electronic eligibility.** For payers that support it, call Stedi's
  eligibility API (270/271) to retrieve benefits. Classify the response as one of:
  ok, transient error, garbage/unparseable, unsupported, or rejected.
- FR-4: **Tier 2 — Phone verification.** When Tier 1 fails, is incomplete, or the
  payer has no electronic support, place a (simulated, for this build) phone call:
  navigate an IVR menu, hold, disclose the caller is an automated assistant, ask the
  required benefit questions, read every number back for the rep to confirm, and
  collect a call reference number.
- FR-5: **Tier 3 — Human escalation.** Any case the agent cannot stand behind is
  handed to the coordinator with a plain-language reason and a follow-up checklist
  naming only the unresolved fields.
- FR-6: The agent tries the cheapest channel first and only moves down a tier on
  defined failure conditions (spec §4, §11) — it never skips Tier 1 to go straight
  to Tier 2 except when the payer is configured phone-only.

### 1.3 Model tool use
- FR-7: A planning model (Amazon Bedrock Converse, tool use) chooses the next tool to
  call for a case from a fixed set: `check_eligibility`, `phone_insurer`,
  `submit_coverage`, `write_record`, `escalate`. The model's brief contains only
  appointment id, payer, procedure, and visit date — never name, DOB, or member ID.
- FR-8: An `OfflinePlanner` (deterministic script, not a model) must produce the same
  tool-call contract as `BedrockPlanner` so the full pipeline is testable and
  demoable without AWS credentials.
- FR-9: A case loop runs at most 8 turns. No terminal tool call within 8 turns is
  treated as an escalation, not a crash.

### 1.4 Safety guards (enforced in code, not by the model)
- FR-10: `submit_coverage` values are compared field-by-field against the payer's
  authoritative raw fields (electronic) or rep-confirmed values (phone). Any
  mismatch locks the case — nothing is written, and `escalate` is the only exit.
- FR-11: `write_record` never accepts a dollar amount from the model. The patient's
  portion is computed entirely in code (`calculator.py`).
- FR-12: `phone_insurer` cannot be called before `check_eligibility` has been tried
  for that case, and cannot be called after a rejected electronic lookup. At most
  one phone attempt per case.
- FR-13: `write_record` only succeeds after an `submit_coverage` has been accepted
  for that case.
- FR-14: Any model error, malformed tool call, or guard violation becomes an
  escalation — never a crash, never a silent skip.

### 1.5 Patient-portion calculation
- FR-15: Dental: compute remaining deductible, coinsurance, and remaining annual
  maximum into an expected patient portion.
- FR-16: Medical: compute copay, remaining deductible, coinsurance, capped by the
  remaining out-of-pocket maximum (medical plans have no annual maximum).
- FR-17: When two plans apply (e.g., medical-then-dental), the estimate is computed
  against the first plan only; the record states "second plan may reduce this."
  Coordination of benefits is explicitly out of scope for calculation.

### 1.6 Write-back and persistence
- FR-18: Verified records are written to a practice-management system client
  (mocked for this build) with retry on transient failure; if the PM system is down,
  the verified record is retained and the case is flagged "enter manually" rather
  than lost.
- FR-19: Every case record persists a trace of which tools were called, in what
  order, and their outcomes (DynamoDB, or local JSON when no table is configured).

### 1.7 Exception handling
- FR-20: Every escalation includes a plain-language reason and a checklist scoped to
  only the unresolved/disputed fields (not a generic "call the insurer" note).
- FR-21: All failure scenarios in spec §11 must be representable and testable:
  hold timeout, rep refusal, IVR dead end, dropped call (one redial), unclear
  answer, API garbage/outage, no API, rejected member, model/payer disagreement,
  missing-reading write attempt, premature phone attempt, model non-termination,
  inactive/non-covered coverage, PM blip (retries), PM down (flag).

### 1.8 Scheduling and operability
- FR-22: A weekly run is triggered on a schedule (EventBridge Scheduler) with no
  human action required to start it.
- FR-23: Fault-injection switches exist for demo/test purposes (`--stedi-fault`,
  `--inject-wrong-reading` equivalents) that visibly label injected results as
  injected in the resulting record.
- FR-24: A coordinator-facing view (initially CLI trace, later a Next.js dashboard)
  shows finished records and the exception list with checklists.

## 2. Non-functional requirements

- NFR-Security-1: The model never receives patient name, DOB, or member ID
  (spec rule 8). Tool implementations look these up out-of-band.
- NFR-Security-2: No real patient data, ever. All fixtures and demo data are
  synthetic.
- NFR-Security-3: Secrets (`STEDI_API_KEY`, AWS credentials) are never committed,
  never logged, and in deployed environments are sourced from AWS Secrets Manager,
  not plaintext env files.
- NFR-Safety-1: The model never performs arithmetic that produces a dollar amount
  used downstream (spec rule 4). All such math is in `calculator.py`, under test.
- NFR-Safety-2: The model never invents or assumes a coverage value; every value
  reported by the model must trace back to a payer-authoritative or
  rep-confirmed source, validated field-by-field before use.
- NFR-Testability: Every external integration (Stedi, Bedrock, phone line, practice
  system, DynamoDB) sits behind an interface with a fixture/fake implementation so
  the full pipeline runs offline, deterministically, in CI.
- NFR-Auditability: Every case produces a durable trace of tool calls and decisions
  sufficient for a human to audit after the fact.
- NFR-Compliance: Call disclosure ("this is an automated assistant") is mandatory on
  every simulated/real call; the system does not claim real telephony where it is
  simulated.

## 3. MVP vs. stretch

MVP = required to demonstrate the hackathon's three requirements (named person +
real external tool + full failure path) end-to-end, offline-first, with a real
Stedi test-mode call. Stretch = valuable but not required to prove the concept.

### MVP (must build)
1. Data models + config (`models.py`, `config.py`)
2. Patient-portion calculator for **dental only**, under TDD (`calculator.py`)
3. Authoritative-value extraction + field validator for Stedi 271 dental responses
   (`validator.py`)
4. `FixtureClient` (saved Stedi responses) and `StediClient` (real test-mode calls)
   behind one `PayerClient` interface
5. `OfflinePlanner` (deterministic) and the agent loop + guards (`agent.py`)
6. Simulated insurer phone line + phone verifier + read-back/extraction logic
   (`phone/`)
7. Escalation checklist builder (`followup.py`)
8. Local JSON store, with a `Store` interface DynamoDB can later implement
   (`store.py`)
9. Mock practice-management client with retry behavior (`pm_client.py`,
   `pm_system/`)
10. Fault-injection switches for garbage/timeout/wrong-reading
11. pytest suite covering guards, calculator, validator, and the failure table in
    spec §11
12. `BedrockPlanner` wired to Amazon Bedrock Converse tool use (live run)
13. DynamoDB-backed `Store` implementation (live run)
14. FastAPI thin API layer exposing case records/exceptions (backend for the
    dashboard and/or CLI trace)

### Stretch (explicitly out of scope until MVP is solid)
- Medical plan type: rule-table medical routing, copay/out-of-pocket-maximum math,
  medical phone questions (spec gap 6) — dental-only is the MVP
- Insurer web portal automation (browser automation) — not automated per spec §5
- Real telephony (Amazon Connect or similar) replacing the simulated line — spec's
  `ConnectLine` stays a placeholder
- EventBridge Scheduler + ECS Fargate deployment (infra) — code must *describe* the
  schedule; deploying it is a later phase
- Next.js coordinator dashboard (beyond a minimal read view) — CLI trace suffices
  for MVP demo
- Coordination of benefits across two plans
- Prior authorization, waiting periods, frequency limits, secondary insurance
- Any production Stedi key / real payer enrollment

## 4. Explicit non-goals (per spec, do not implement)
- The model must never calculate patient responsibility.
- The model must never invent or assume coverage values.
- No chatbot/RAG interface — this is a scheduled agent that acts, not something a
  user converses with.
- No bypassing of the "human does not do the last step" requirement — the agent
  writes the record; humans only triage the exception list.
