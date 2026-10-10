# Coverage Agent — Phased Implementation Plan

This replaces the spec's "Build plan" (§15) with a plan grounded in the fact that
**nothing exists yet**. Each phase has explicit acceptance criteria. Do not start a
phase until the previous one's criteria are met. **Do not start Phase 1 without
explicit user approval of this plan.**

## Phase 0 — Planning & project initialization (this phase)
**Goal:** requirements, architecture, repo skeleton, standards, no business logic.

Deliverables:
- `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`,
  `docs/RISKS.md`, `CLAUDE.md`
- Backend package skeleton with interface stubs only (no logic)
- `pyproject.toml`, `.env.example`, `.gitignore`, pytest configured and passing on
  smoke tests

**Acceptance criteria:**
- [ ] All docs above exist and reflect "nothing built yet"
- [ ] `pytest` runs green on smoke tests only (imports, config, health endpoint)
- [ ] No AWS calls, no business logic, no secrets committed
- [ ] User has reviewed and approved this plan before Phase 1 begins

## Phase 1 — Core safety-critical logic (TDD, offline only)
**Goal:** the parts that must never be wrong, built test-first, with zero AWS
dependency.

Scope:
- `models.py` finalized (dental-only fields for MVP)
- `calculator.py`: dental patient-portion math (deductible, coinsurance, annual
  maximum), with tests written *before* implementation
- `validator.py`: `extract_authoritative()` for a Stedi-shaped 271 dict, and
  `compare_reading()` field-by-field comparator, tests first
- `agent.py` guard logic (turn limit, phone-sequencing rule, no-write-without-match,
  no-amount-from-model) against a **misbehaving fake planner** fixture
- `FixtureClient` returning saved 271-shaped JSON (ok / garbage / rejected /
  transient cases)
- `OfflinePlanner` deterministic script driving all 14 synthetic cases end-to-end
- `LocalJSONStore`

**Acceptance criteria:**
- [ ] 100% of calculator and validator branches covered by tests written before the
  code (TDD commits show test-then-implementation)
- [ ] A fake planner that tries to call `write_record` without a matching
  `submit_coverage`, or `phone_insurer` before `check_eligibility`, is rejected by
  the guard in a test — not by convention
- [ ] Full offline run (`OfflinePlanner` + `FixtureClient` + `LocalJSONStore`)
  processes all synthetic cases and produces the §11 failure table outcomes
- [ ] No network calls occur in this phase's test suite (enforced via a pytest
  fixture that fails the test if sockets are opened)

## Phase 2 — Phone-tier simulation (done, voice-enabled)
**Goal:** Tier 2 logic, fully simulated, with the read-back guarantee under test.

Scope (as built):
- `phone/dialogue.py`: `Speaker`/`DialogueTurn` — structured transcript model,
  separate from both authoritative benefit data and audio.
- `phone/extraction.py`: `FIELD_QUESTIONS` (single source of truth, also used by
  `followup.py`), deterministic marker-based parsing into confirmed/ambiguous/
  missing — never fabricates a value.
- `phone/simulated_line.py`: `CallScript`/`FieldScript` loaded from
  `fixtures/phone/<payer_id>.json`; `SimulatedInsurerLine` implements the
  (refined) `InsurerLine` interface — disclosure, hold, ask, misheard-value
  injection, ambiguity/clarification, always-reject-readback, call drop.
- `phone/verifier.py`: `run_phone_check` state machine (dial → menu → hold →
  disclose → ask/clarify/read-back per field → reference number), redial-once
  on drop; `SimulatedPhoneClient` is the real (non-fake) `PhoneClient` used
  outside tests.
- `phone/speech.py`: `PollySpeechAdapter` (boto3, us-west-2, neural, MP3,
  Matthew/Joanna, text/voice/engine/region caching, graceful error handling)
  and `MockSpeechAdapter` (default everywhere except explicit `--live` demo
  runs) — presentation only, never consulted by `run_phone_check` or `agent.py`.
- `followup.py` checklist builder for every failure mode in spec §11, plus
  `missing_verified_allowed_amount` (Phase 1.5's financial safety gate).
- `scripts/demo_phone_call.py`: runnable 3-scenario demo (successful fallback,
  incomplete verification, insurer/model disagreement), labeled
  "SIMULATED INSURER CALL".

**Acceptance criteria:**
- [x] A test proves a misheard number ("$150" vs "$1,500") is caught by read-back
  and corrected before it reaches `submit_coverage`
  (`test_phone_verifier.py::TestMisheardNumberCaughtByReadback`)
- [x] A test proves a hold over 45 minutes produces a "call back later"
  escalation, not a hang (`TestHoldTimeout`)
- [x] A test proves a rep refusal produces a "call manually" escalation with all
  five questions in the checklist (`TestRepRefused`, `test_followup.py`)
- [x] A test proves a dropped call redials exactly once
  (`TestDroppedCallRedialsExactlyOnce`)

Real telephony (`phone/connect_line.py`) remains an unimplemented placeholder,
unchanged — this phase only builds the simulated line and its voice rendering.

## Phase 3 — Live Stedi integration
**Goal:** prove the agent calls a real third-party tool it did not build.

Scope:
- `StediClient` against `POST /2024-04-01/change/medicalnetwork/eligibility/v3`
- `appointments.live.json` using Stedi's exact dental mock subscriber values
  (Cigna, MetLife, UnitedHealthcare, Ameritas, Anthem BCBS of CA), service type `35`
- Run each mock through `validator.extract_authoritative`; fix any parsing gap
- At least one AAA error mock (42 or 75) wired as a real-failure test case
- `--stedi-fault` fault-injection wrapper (garbage, timeout), clearly labeled in
  the resulting record as injected

**Acceptance criteria:**
- [ ] A live test-mode call to Stedi succeeds and `validator.py` extracts active/
  deductible/coinsurance/annual-max correctly for at least 3 of the listed mock
  payers
- [ ] The AAA-42 mock produces a real `check_eligibility -> transient/rejected`
  outcome (not simulated) that routes to Tier 2
- [ ] Injected garbage/timeout cases are visually and textually labeled
  "(injected fault for the demo)" in the stored record
- [ ] No production Stedi key or real patient data anywhere in the repo

## Phase 4 — Live Bedrock tool-use + DynamoDB
**Goal:** prove a model — not a script — is choosing tools, with persistence.

Scope:
- `BedrockPlanner` using Bedrock Converse tool use, `BEDROCK_MODEL_ID` configurable
- `DynamoDBStore` implementing `Store`, table keyed on `appt_id`
- `--inject-wrong-reading` to force a model/payer disagreement for the guard demo
- Prompt/tool-schema tuning based on trace review if the model picks poor tools

**Acceptance criteria:**
- [ ] A live hybrid run (`--live --trace`) completes all synthetic cases using real
  Bedrock + real Stedi + simulated phone, writing to a real DynamoDB table
- [ ] The injected wrong-reading case produces `submit_coverage -> REJECTED` with
  both values shown, case locked, no amount written
- [ ] Guard tests from Phase 1 still pass with `BedrockPlanner` substituted in
  (interface held, not just honored by the offline planner)

## Phase 5 — Write-back, FastAPI, exception review
**Goal:** finish the "no retyping" promise and give the coordinator a surface.

Scope:
- `pm_client.py` + `pm_system/` mock with retry/backoff, and a 503 failure path
  ("enter manually") test
- FastAPI read endpoints: list case records, list exceptions with checklists
- Minimal auth-free read API (hackathon scope; note production auth as a gap)

**Acceptance criteria:**
- [x] A simulated PM 503 produces a retained, verified record flagged "enter
  manually," not a dropped case
- [x] FastAPI `/cases` and `/cases/{appt_id}` return the same data the CLI trace
  shows (no separate `/exceptions` endpoint — escalation data is just a field on
  the case record, per `models.py`'s `EscalationReason`)
- [x] No business logic duplicated between the API and `agent.py` — `api/main.py`
  only reads from `Store`

## Phase 6 — Infrastructure (CDK) and scheduling
**Goal:** "it runs without her" becomes literally true.

**Not done.** The ECS Fargate + EventBridge Scheduler production pipeline
described below, and in `docs/ARCHITECTURE.md` §1, has not been built — there is
no scheduled, unattended run of the live agent against real Bedrock/Stedi/
DynamoDB anywhere. What *is* built and deployed under `infra/` is a deliberately
much smaller, separate CDK stack (`CoverageAgentDashboardStack`) for Phase 9's
public demo surface — see `infra/README.md`. It has no relationship to this
phase's scope: no ECS, no EventBridge, no Secrets Manager, no live Bedrock/Stedi
calls, and it reads from its own `coverage-agent-demo-public` table, never the
real `coverage-agent-cases` table. Do not treat that deployment as satisfying
any of this phase's acceptance criteria.

Scope (still not built):
- CDK app: ECS Fargate task/service, EventBridge Scheduler weekly rule, DynamoDB
  table, Secrets Manager secret for `STEDI_API_KEY`, CloudWatch log group + alarms
- IAM least-privilege task role

**Acceptance criteria:**
- [ ] `cdk synth` succeeds with no hardcoded secrets in synthesized templates
- [ ] A deployed sandbox stack runs one scheduled invocation end-to-end and writes
  to the real DynamoDB table
- [ ] CloudWatch shows logs and at least one alarm (e.g., escalation-rate or task
  failure) configured

## Phase 7 — Frontend dashboard
**Goal:** replace CLI trace reading with a coordinator-usable view.

Scope (as built, exceeds original scope):
- Next.js + TypeScript app consuming the FastAPI read API: case list, per-case
  detail view, real/simulated labeling throughout (never implies a live call or
  live model invocation where the record doesn't support it)
- `/demo` — a three-scenario, step-by-step replay of real recorded case records
  (one VERIFIED, two FLAGGED/escalated) with synchronized Polly-narrated audio
  for the phone-call step; not part of the original Phase 7 scope, added for
  Phase 9's demo polish
- Deployed to AWS Amplify Hosting as a static export, reading a public,
  read-only API — see `infra/README.md`

**Acceptance criteria:**
- [x] Dashboard renders the three approved demo scenarios with correct
  verified/flagged split
- [x] No write path exists from the frontend into the agent's decisions — the
  Lambda/API behind it structurally cannot import `planner.py`, `payer_client.py`,
  `phone/*`, `pm_client.py`, or `agent.py` (see `infra/README.md`)

## Phase 8 — Stretch: medical plan support
Only if time remains after Phase 6: rule-table medical routing, copay/out-of-pocket
math, medical phone questions, fixtures, tests. Spec explicitly marks this
optional. **Not built** — dental-only remains the MVP scope.

## Phase 9 — Demo polish
Failure-heavy demo dataset, on-screen labeling of real vs. simulated/injected,
README that runs clean, writeup, video. No new business logic.

**Done, for the three-scenario public demo** (one VERIFIED, two FLAGGED —
insurer refusal and a model/payer field mismatch): deployed dashboard + `/demo`
replay with provenance labeling ("Replay of a recorded run — not a live agent
invocation", "SIMULATED INSURER CONVERSATION"), no fabricated audio/transcript
where a recording doesn't exist. **Not done:** a video walkthrough, and the
broader 14-case failure-mode demo dataset from spec §11 — the public demo
covers 3 representative cases, not the full set.

---

**Gate:** phases run in order. A phase is not "mostly done" — its acceptance
criteria are binary. If a live AWS phase (3/4/6) is blocked, the offline Phase 1/2
path remains the fallback demo, exactly as spec §15/§18 anticipates.
