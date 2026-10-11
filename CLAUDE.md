# CLAUDE.md

Guidance for Claude Code (and any engineer) working in this repository.

## Project status

`docs/coverageagentSPEC.md` is a planning document from before this repository
existed; treat its "Built"/"Done"/"tested" language as aspirational unless this
file or `docs/IMPLEMENTATION_PLAN.md` says otherwise. As of the current state of
this repo:

**Implemented and under test** (backend, `backend/src/coverage_agent/`):
Stedi client (live test-mode calls + fixtures), Bedrock planner (live tool-use
calls, requires Bedrock model access on the AWS account) + offline deterministic
planner, simulated phone tier (hold timeouts, dropped-call redial, misheard-number
read-back, rep refusal — all per spec §11), `calculator.py`/`validator.py` and the
`agent.py` guard layer, DynamoDB + local-JSON store, mock practice-management
system with retry/backoff, and a FastAPI read API.

**Deployed to AWS, but as a read-only public DEMO, not the production pipeline**:
`infra/` is a CDK stack (`CoverageAgentDashboardStack`) that deploys a separate
`coverage-agent-demo-public` DynamoDB table (exactly 3 synthetic, recorded case
records — see `infra/README.md`), a Lambda (the same FastAPI app via Mangum)
behind an API Gateway HTTP API, and a Next.js static export on AWS Amplify
Hosting — including `/demo`, a step-by-step replay of those 3 recorded cases with
Polly-narrated audio for the phone-call steps. This stack cannot invoke Bedrock,
Stedi, or Polly at request time, and has no write path — see `infra/README.md`
for exactly what it does and doesn't expose. **This is not** the ECS
Fargate + EventBridge Scheduler production pipeline that
`docs/ARCHITECTURE.md`/`docs/IMPLEMENTATION_PLAN.md` Phase 6 describes — that
pipeline (running the live agent on a schedule against real Bedrock/Stedi/
DynamoDB) has not been built. The private `coverage-agent-cases` table referenced
elsewhere is for that pipeline and is never touched by anything in `infra/`.

Follow `docs/IMPLEMENTATION_PLAN.md`'s phase gating for anything not covered
above: do not jump ahead to a later phase's scope while an earlier phase's
acceptance criteria are unmet, and don't assume a component works until you've
personally verified it in this repo.

## Non-negotiable safety rules

These come directly from the product spec (§10) and are the reason this project
exists. Any code change touching `agent.py`, `calculator.py`, or `validator.py`
must be checked against this list before merging. **Do not silently change or
relax these — if a rule seems wrong, raise it with the user, don't route around it.**

1. The model never performs arithmetic that produces a dollar amount used
   downstream. All patient-portion math lives in `calculator.py`, in plain Python,
   under test. `write_record` must never accept an amount parameter from the model.
2. The model never invents or assumes a coverage value. Every value the model
   reports via `submit_coverage` must be validated field-by-field against an
   authoritative source (`validator.py`) before it can be used.
3. Any mismatch between the model's reading and the authoritative source locks the
   case: nothing is written, and `escalate` is the only legal next action.
4. The model's brief contains only appointment id, payer, procedure, and visit
   date. Patient name, date of birth, and member ID are resolved by tools and must
   never be sent to the model, logged in model-facing prompts, or included in
   traces the model can see.
5. `phone_insurer` cannot be called before `check_eligibility` has been attempted
   for that case, cannot be called after a rejected electronic lookup, and can be
   called at most once per case.
6. `write_record` only succeeds after an accepted `submit_coverage` for that case.
7. Every number read back on a phone call must be confirmed by the rep; a
   correction triggers another read-back; three failed rounds escalates.
8. A hold longer than 45 minutes ends the call and escalates "call back later." A
   dropped call is redialed exactly once before escalating.
9. Unknown, incomplete, or conflicting information escalates — it is never guessed,
   defaulted, or silently dropped.
10. A model error, malformed tool call, or no terminal tool call within 8 turns
    becomes an escalation, never a crash and never a silent no-op.

## Security constraints

- **Synthetic data only.** No real patient names, DOBs, member IDs, or payer
  credentials anywhere in the repo — code, fixtures, tests, docs, or commit
  history. If you're unsure whether data is synthetic, ask before committing it.
- **Never commit credentials.** `STEDI_API_KEY` and AWS credentials live in
  `.env` locally (gitignored) and in AWS Secrets Manager when deployed. Never put
  a real key in a fixture, test, or example file — `.env.example` holds only
  placeholders.
- **Least privilege.** Any IAM role defined in `infra/` grants only the specific
  actions/resources the task needs (its own DynamoDB table, its own Secrets
  Manager secret, Bedrock invoke on the configured model) — no wildcard resources.
- **No PHI to the model.** Enforced structurally (see rule 4 above), not just by
  prompt instruction. If you add a new tool or planner input, verify it cannot
  carry PHI into the model context.
- **No PHI/secrets in logs.** CloudWatch log statements must not include member
  IDs, DOBs, patient names, or API keys. Log the appointment id and non-identifying
  fields instead.
- **Polly is presentation only.** `phone/speech.py` renders audio for an
  already-complete phone transcript (`phone/verifier.py`'s `PhoneCheckResult`).
  It must never be called from inside `run_phone_check`/`agent.py`, and
  nothing it returns may influence a coverage value, a verification decision,
  or a case's status — synthesis failing must never change what a case
  concluded. Default to `MockSpeechAdapter` everywhere (tests, and the demo
  unless `--live` is passed); never construct a real `PollySpeechAdapter`
  boto3 client in a test. AWS credentials for Polly come from boto3's default
  chain, same as every other AWS client here — never hardcoded.

## Coding standards

- **Python 3.12**, fully type-hinted. Public functions and class methods require
  type annotations on parameters and return values.
- **Pydantic v2** for all data contracts crossing a module boundary (tool
  inputs/outputs, API request/response bodies, store records). Don't pass around
  bare dicts for structured data.
- **Interfaces over concretions.** Every external dependency (Stedi, Bedrock, the
  phone line, the practice-management system, DynamoDB) is accessed through an
  abstract interface (`PayerClient`, `Planner`, `Store`, `PMClient`, phone line
  protocol) with at least one fixture/fake implementation. Business logic
  (`agent.py`, `calculator.py`, `validator.py`, `followup.py`) must depend only on
  these interfaces, never on a concrete AWS/Stedi/HTTP client directly.
- **No premature abstraction.** Build the interface each integration actually
  needs; don't add configurability or hooks beyond what the current phase requires.
- **Formatting/linting:** `ruff format` and `ruff check` (configured in
  `pyproject.toml`). Fix lint findings rather than suppressing them unless there's
  a documented reason.
- **No comments explaining what code does.** Only comment a non-obvious *why*
  (e.g., "service type 35 required by Stedi dental mocks, not 40" ) — see
  `docs/coverageagentSPEC.md` §9 for examples of the kind of constraint worth a
  comment.
- **Don't implement business logic ahead of its planned phase.** If you're in
  Phase 0/1 scaffolding, stub methods should raise `NotImplementedError` with a
  docstring describing the contract, not a half-finished implementation.

## Testing requirements

- **Test-driven development for calculations and safety guards.** For
  `calculator.py`, `validator.py`, and the guard logic in `agent.py`: write the
  failing test first, from the spec's rule or failure table, then implement.
- **pytest** is the test runner; `pytest-asyncio` for async code; `moto` for
  mocking AWS services (DynamoDB, Secrets Manager) in tests — never hit real AWS
  from the unit test suite.
- **No network calls in unit tests.** Stedi, Bedrock, and the practice-management
  system must be exercised through fixtures/fakes in `tests/`. Live-service tests
  (Phase 3+) are a separate, explicitly-marked suite (e.g. `@pytest.mark.live`)
  that is never part of the default `pytest` run.
- **Every failure mode in spec §11 needs a test** once its owning phase is built:
  hold timeout, rep refusal, IVR dead end, dropped call, unclear answer, API
  garbage/outage, no API, rejected member, model/payer disagreement, write-without-
  match attempt, premature/duplicate phone attempt, planner non-termination,
  inactive/non-covered coverage, PM blip vs. PM down.
- **Guard tests must use a misbehaving fake planner**, not just the well-behaved
  `OfflinePlanner` — the point of the guard layer is holding even when the model
  doesn't cooperate.
- **Coverage expectation:** `calculator.py` and `validator.py` should be at or
  near 100% branch coverage given their safety-criticality; other modules should
  have meaningful coverage of success and failure paths, not just the happy path.

## Project architecture (summary — full detail in `docs/ARCHITECTURE.md`)

Monorepo:
- `backend/` — Python 3.12 agent core, FastAPI read API (`src/coverage_agent/`),
  mock practice-management system (`pm_system/`), fixtures, tests
- `frontend/` — Next.js + TypeScript read-only coordinator dashboard and public
  `/demo` replay
- `infra/` — AWS CDK app for the read-only public demo stack (see "Project
  status" above); the ECS Fargate/EventBridge production pipeline is not built
- `docs/` — spec, requirements, architecture, implementation plan, risks

Core flow: EventBridge Scheduler → ECS Fargate task → per-case loop in `agent.py`
asks a `Planner` (Bedrock or offline script) for the next tool among
`check_eligibility` (Stedi), `phone_insurer` (simulated line), `submit_coverage`
(validated against authoritative data), `write_record` (code-computed amount,
written to the mock PM system), `escalate` (checklist to the coordinator). Every
tool call and outcome is persisted (DynamoDB or local JSON) and readable through
the FastAPI API.

## Working agreements

- Don't silently change a business rule from the spec. If a rule seems wrong or
  ambiguous, surface it to the user rather than reinterpreting it unilaterally.
- Don't deploy infrastructure or write to real AWS resources without the user's
  explicit go-ahead for that specific action.
- Keep phases honest: don't mark a phase's acceptance criteria as met unless every
  checkbox in `docs/IMPLEMENTATION_PLAN.md` is actually true, not "mostly true."
