# Coverage Agent

An AI agent that verifies dental insurance benefits for an oral surgery
practice's upcoming cases, so the coordinator who normally does this by phone
only has to look at the cases it genuinely can't resolve.

## The problem

At a small oral surgery practice, one coordinator manually verifies insurance
coverage for every upcoming surgical case (extractions, wisdom teeth, bone
grafts, implants). Most payers don't offer a usable API for this, so she ends
up on the phone: roughly 75% of checks require a call, each with about a
15-minute hold, and she makes 20+ calls a day. That's close to 25 hours a week
spent on hold before she even gets an answer. The number she comes back with
(deductible remaining, coinsurance, annual max) drives the patient's estimate
and deposit, so it has to be right — a wrong number is a billing problem, not
just an inconvenience.

Coverage Agent automates this check. It tries the cheap path first (an
electronic eligibility API) and only falls back to a phone call when the
electronic path fails or isn't offered. Every number it produces is checked
against an authoritative source before it's used for anything; if it can't
confirm a number with confidence, it stops and hands the case to the
coordinator with a plain-language explanation of what's still unresolved,
instead of guessing.

## Live demo

**https://main.d267yjufjz1jg9.amplifyapp.com/demo/** — a three-scenario replay
of real, recorded case records (one successful verification, one insurer
refusal, one model/payer field mismatch), with synchronized narrated audio for
the phone-call step. Each scenario clearly states it's a **replay of a
recorded run, not a live agent invocation** — this public deployment cannot
call Bedrock, Stedi, or Polly, and has no write path (see
`infra/README.md`). It is a separate, much smaller thing than the production
pipeline described later in this README — see "What's implemented vs. what's
planned."

## Responsible AI disclosure

> All insurer interactions in the public demo are simulated. Phone
> conversations, representative behavior, and refusal scenarios are
> scripted, with synthesized voices. No real insurance carrier was
> contacted by phone. All displayed carrier names are fictional, and all
> patient and case data is synthetic.

Concretely, in every public-facing surface (the dashboard, `/demo`, and the
static export):

- **Real**: the separate live-demo script (`backend/scripts/
  live_bedrock_demo.py`) genuinely calls Amazon Bedrock (Claude Haiku 4.5,
  tool use) and Stedi's **test-mode** eligibility API — see "What's
  implemented vs. what's planned" below. Neither is ever invoked by the
  public dashboard/demo at request time.
- **Simulated, not real**: the insurer phone call in all three public
  scenarios (`SimulatedPhoneClient`) — scripted dialogue, synthesized with
  Amazon Polly, never a real call to a real insurer.
- **Fictional, not real, carrier names**: the public demo's two synthetic
  payers display as **Harborview Dental (HD)** and **Northbay Dental
  (NB)** — see `frontend/src/lib/insurers.ts`. Their internal identifiers
  (`HARBORVIEW_INCOMPLETE`, `NORTHBAY_UNSUPPORTED`) are our own synthetic
  fixture names, not real payer IDs. An unrecognized payer id is always
  shown as "Insurance carrier" — the UI never derives a name from the id
  string itself. No real carrier logo, trademark, or brand color is used
  anywhere in this project.
- **Synthetic, not real, patient/case data**: every public demo record
  uses a fabricated patient and appointment; `docs/coverageagentSPEC.md`,
  `docs/RISKS.md`, and `docs/IMPLEMENTATION_PLAN.md` occasionally name
  *real* carriers Stedi's test-mode API documents mocks for (MetLife,
  Cigna, Ameritas, etc.) — those are factual descriptions of Stedi's own
  external test catalog, not carrier names used anywhere in a displayed
  demo record.
- **Mock, not real, write-back**: `write_record` writes to an in-repo mock
  practice-management system (`backend/pm_system/`), never a real one.

## How it works

For each case, an agent loop (`backend/src/coverage_agent/agent.py`) asks a
planner — either a real language model (Amazon Bedrock) or a deterministic
offline script — which tool to call next, out of:

1. **`check_eligibility`** — an electronic eligibility lookup against the
   payer, via [Stedi](https://www.stedi.com/)'s eligibility API. This is the
   cheap, instant path and is always tried first.
2. **`phone_insurer`** — a simulated phone call to the insurer, used only
   when electronic eligibility fails, returns nothing usable, or isn't
   offered for that payer. The call is modeled as a real phone call would go:
   dial, navigate a menu, possibly sit on hold, get benefit values read out
   loud, and read every number back to the rep to catch mishearing before
   accepting it.
3. **`submit_coverage`** — the model reports what it believes the coverage
   values are, based on whichever of the above it used. This claim is never
   trusted on its own.
4. **`write_record`** — write a finished record (with the patient's expected
   portion) to the practice-management system. Only reachable after
   `submit_coverage` has been checked and accepted.
5. **`escalate`** — stop and hand the case to the coordinator, with a
   plain-language reason and a checklist of exactly what's unresolved.

The model never does arithmetic and never gets the final say on whether a
value is correct. Every value it reports via `submit_coverage` is compared,
field by field, against an authoritative source — the raw electronic
eligibility response, or the rep-confirmed phone reading — by
`validator.py`, in plain Python. If anything doesn't match, the case is
locked: nothing gets written, and `escalate` is the only tool left available.
Patient-portion dollar math lives entirely in `calculator.py`, separate from
the model, so a number entered into the practice system was never computed
by an AI call.

The model also never sees patient-identifying information. It's given only
an appointment id, payer, procedure codes, and visit date — never the
patient's name, date of birth, or member ID. Those are resolved by tools
(the Stedi client, the phone simulator) using data the model never has
access to.

## Architecture

```
                         ┌──────────────────────────┐
  (per-case loop)  ──────▶    agent.py                │
                         │    - asks Planner for the  │
                         │      next tool             │
                         │    - enforces safety rules │
                         └───────────┬────────────────┘
                                     │
                 ┌───────────────────┼────────────────────┐
                 ▼                   ▼                     ▼
          Planner               Stedi eligibility      Store
          (BedrockPlanner or     API (270/271,          (DynamoDBStore or
           OfflinePlanner)       test mode)              LocalJSONStore)
                                     │
                                     ▼ (only if Tier 1 fails)
                          Simulated insurer phone line
                          (SimulatedPhoneClient; real
                           telephony is not built)
                                     │
                                     ▼
                          Mock practice-management system
                          (write-back with retry on failure)

                                     ▲
                                     │  reads case records
                          FastAPI read API  ◀── Next.js dashboard
                          (/cases, /cases/{id})   (read-only)
```

Every external dependency is accessed through a small interface, with at
least one real implementation and one fixture/fake implementation, so the
agent loop itself never depends on a concrete AWS or HTTP client:

- **`Planner`** — `BedrockPlanner` (Amazon Bedrock Converse API, tool use)
  or `OfflinePlanner` (a deterministic script, no network, used in tests
  and offline demos).
- **`PayerClient`** — `StediClient` (real Stedi calls) or `FixtureClient`
  (saved JSON responses, used in tests).
- **`Store`** — `DynamoDBStore` or `LocalJSONStore` (a local JSON file;
  used automatically whenever `TABLE_NAME` isn't set, so running this
  project locally never requires AWS).
- **`PMClient`** — talks to the mock practice-management system
  (`backend/pm_system/`), with retry/backoff for transient failures.

## What's implemented vs. what's planned

**Implemented and tested today** (108 backend tests passing, 100% branch
coverage on `calculator.py`/`validator.py`, 113 frontend tests passing):

- Case data model, agent loop, and all of the safety-guard logic described
  above (`calculator.py`, `validator.py`, the guard logic in `agent.py`)
- Simulated phone-call tier, including hold timeouts, dropped-call redial,
  misheard-number correction via read-back, and rep refusal — all under test
- Live Stedi integration (real electronic eligibility calls, test-mode key)
- Live Amazon Bedrock integration (`BedrockPlanner`, real tool-use calls) —
  note: this requires an AWS account with Bedrock model access granted; the
  code path, tests, and `OfflinePlanner` fallback are all in place, but it
  has not been run end-to-end against the real Bedrock API in every
  environment due to an account-level entitlement step
- DynamoDB-backed persistence (`DynamoDBStore`), with `LocalJSONStore` as the
  no-AWS-needed default
- A FastAPI read API (`/health`, `/cases`, `/cases/{appt_id}`) over
  whichever `Store` is configured
- A Next.js dashboard that reads from that API: a case list, a per-case
  detail view, and `/demo` — a three-scenario replay of recorded cases with
  Polly-narrated audio (see the frontend's `README.md`). No write path at
  all: it never calls Bedrock, Stedi, or the practice system at request
  time, and never computes a dollar amount itself.
- A mock practice-management system with retry/backoff, including a
  simulated-outage path that flags "enter manually" instead of silently
  dropping a verified case
- **Deployed to AWS, but only as a read-only public demo, not the production
  pipeline** — a small CDK stack (`infra/`) provisions a `coverage-agent-
  demo-public` DynamoDB table (exactly 3 synthetic records), a Lambda running
  the same FastAPI app behind an API Gateway HTTP API, and the Next.js
  dashboard as a static export on AWS Amplify Hosting. See the Live demo
  link above and `infra/README.md` for exactly what this does and doesn't
  expose — it structurally cannot invoke Bedrock, Stedi, or Polly, and has
  no write path.

**Not yet built:**

- The production pipeline from `docs/ARCHITECTURE.md` — ECS Fargate task,
  weekly EventBridge Scheduler rule, Secrets Manager, CloudWatch alarms,
  running the live agent unattended against real Bedrock/Stedi/DynamoDB.
  This is a different, much larger thing than the deployed public demo
  above; don't confuse the two (see `docs/IMPLEMENTATION_PLAN.md` Phase 6).
- Real telephony (an actual phone call to a real insurer) — today's phone
  tier is a realistic simulation (`phone/simulated_line.py`), not a live
  call. `phone/connect_line.py` is an intentionally unimplemented
  placeholder for a future Amazon Connect integration.
- Medical (non-dental) plan support — the routing rules, math, and phone
  questions are dental-specific for now.

See `docs/IMPLEMENTATION_PLAN.md` for the full phase-by-phase breakdown and
acceptance criteria, and `docs/ARCHITECTURE.md` for the target deployed
architecture.

## Local setup

### Backend

Requires Python 3.12.

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # see "Configuring environment variables" below
pytest
```

Run the API locally:

```bash
# from backend/, with the venv active
uvicorn coverage_agent.api.main:app --reload --port 8000
```

With `TABLE_NAME` unset in `.env` (the default), the API reads from a local
JSON file instead of DynamoDB, so this works with no AWS credentials at all.
To populate that file with a few demo cases first:

```bash
python scripts/seed_demo_cases.py
```

### Frontend

Requires Node.js (see `frontend/package.json` for the Next.js/React
versions in use).

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000. The dashboard expects the backend API to be
running (see above) at the URL set in `.env.local`.

To run the frontend's checks:

```bash
npm run test       # Vitest + React Testing Library
npm run lint       # ESLint
npx tsc --noEmit
npm run build
```

## Configuring environment variables

Nothing in this repository needs real credentials to run locally — the
default configuration uses `LocalJSONStore`, `OfflinePlanner`/fixture data,
and a simulated phone line, none of which touch AWS or the real internet.

Both example files contain only placeholders or safe, non-secret defaults —
never copy a real value into them:

- **`backend/.env.example` → `backend/.env`** — covers Stedi, Bedrock/AWS,
  persistence, and practice-management settings. Leave `STEDI_API_KEY`,
  `TABLE_NAME`, and `AWS_PROFILE` unset unless you specifically need to
  exercise the live Stedi/Bedrock/DynamoDB path; everything else has a
  working default.
- **`frontend/.env.local.example` → `frontend/.env.local`** — just the
  backend API's base URL.

If you do need a real Stedi key for local testing, it must be a **test-mode**
key only — never a production key — and it belongs in your local `.env`
file, never in a commit. `.env` and `.env.local` are both gitignored; only
the `.example` files are tracked. The same applies to AWS credentials: use
your normal local AWS credential chain (a named profile via `AWS_PROFILE`,
or `aws configure`) rather than ever writing a key into a file in this repo.

## Contributing

This project is still early and moving across phases (see
`docs/IMPLEMENTATION_PLAN.md`), so keep changes scoped to the phase they
belong to.

- Create a branch off `main` for your change (`git checkout -b
  your-name/short-description`).
- Keep commits focused; write tests first for anything touching
  `calculator.py`, `validator.py`, or the guard logic in `agent.py` — see
  `CLAUDE.md` for why those files are held to a stricter standard.
- Run the backend (`pytest`, `ruff check`, `ruff format`, `mypy`) and
  frontend (`npm run test`, `npm run lint`, `npx tsc --noEmit`) checks
  before opening a PR.
- Open a pull request against `main` and describe what phase or issue the
  change addresses. Don't merge your own PR if someone else is available to
  review it.
- Never commit a real API key, AWS credential, or patient-identifying data —
  this repo uses synthetic data only (see `CLAUDE.md`'s security
  constraints).

## Repository layout

| Path | What it is |
|---|---|
| `docs/coverageagentSPEC.md` | Original product spec (a planning document — treat "built"/"done" language in it as aspirational, not current state) |
| `docs/REQUIREMENTS.md` | Functional/non-functional requirements, MVP vs. stretch |
| `docs/ARCHITECTURE.md` | Target AWS architecture and component design |
| `docs/IMPLEMENTATION_PLAN.md` | Phased build plan with acceptance criteria |
| `docs/RISKS.md` | Technical risks and mitigations |
| `CLAUDE.md` | Coding standards, security constraints, testing requirements |
| `backend/` | Python 3.12 agent core, FastAPI read API, mock practice-management system |
| `frontend/` | Next.js + TypeScript read-only coordinator dashboard + public `/demo` replay — see `frontend/README.md` |
| `infra/` | AWS CDK app — deployed, but only the read-only public demo stack. The production ECS/EventBridge pipeline is not built |
| `infra/README.md` | What's deployed, its security boundaries, and the manual deployment process |

## Safety rules this project will not compromise on

See `CLAUDE.md` for the full list. In short: the model never does the
arithmetic, never invents a coverage value, never sees patient-identifying
data, and every number it reports is checked against an authoritative source
before anything is written. Unknown or conflicting information always
escalates to the coordinator rather than being guessed.
