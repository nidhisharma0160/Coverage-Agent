# Coverage Agent

An AI agent that verifies dental insurance benefits for an oral surgery
practice's upcoming cases, so the treatment coordinator who normally does this
by phone only has to look at the cases the agent genuinely can't resolve.

<img width="1628" height="920" alt="image" src="https://github.com/user-attachments/assets/dbb8d33c-2cde-4d55-a95a-84d939de5a18" />


**Live demo:** [https://main.d267yjufjz1jg9.amplifyapp.com/demo/](https://main.d267yjufjz1jg9.amplifyapp.com/#how-it-works)


**Demo Video:** https://www.youtube.com/watch?v=tycKFdEoTD8

> **Prototype.** All patient and case data is synthetic, the public demo's
> insurers are fictional, and insurer phone calls are simulated. This is not a
> production insurance coverage guarantee. See
> [Responsible AI disclosure](#responsible-ai-disclosure).

## The problem

At a small oral surgery practice, one treatment coordinator manually verifies
insurance coverage for every upcoming surgical case (extractions, wisdom teeth,
bone grafts, implants). Electronic eligibility answers often leave out details
a surgery depends on, so the check usually ends in a phone call: roughly 75% of
checks require a call, each with about a 15-minute hold, and 20+ calls a day.
That's close to 25 hours a week on hold.

The numbers that come back (deductible remaining, coinsurance, annual maximum
remaining) drive the patient's estimate and deposit, so they have to be right.
A wrong number is a billing problem, not just an inconvenience.

## Who it's for

The **insurance / treatment coordinator** at a dental or oral surgery practice:
the one person who verifies benefits before each surgery and explains the
estimate to the patient.

## What the agent automates

For each upcoming case, Coverage Agent does what the coordinator would:

1. **Checks coverage electronically first** through
   [Stedi](https://www.stedi.com/)'s eligibility API. This is cheap and fast.
2. **Calls the insurer only if it has to** (in this project, a simulated call).
   It asks for each benefit and reads every number back to the rep to catch
   mishearing.
3. **Submits what it found**, which plain code then checks field by field
   against the source evidence.
4. **Writes the finished record**, with the patient estimate computed in plain
   Python, never by the model.
5. **Escalates anything it can't confirm**, with a plain-language reason and a
   checklist for the coordinator. It never guesses.

### Why this is an agent, not a chatbot

There's no conversation with a user. Given only a case brief, the model on
Amazon Bedrock decides each turn which tool to call next, sees the result, and
keeps going until it reaches a terminal action (`write_record` or `escalate`).
It has to choose the right channel, recover from failures, and know when to
stop. Plain code around it enforces the order of operations and owns every
safety-critical decision, so a misbehaving model can't write a wrong record.

## The tools the agent calls

| Tool | What it does |
|---|---|
| `check_eligibility` | Electronic eligibility lookup via Stedi (270/271). Always tried first. |
| `phone_insurer` | Simulated phone call to the insurer: menu, hold, benefit questions, read-back of every number. Only allowed after the electronic check, never after a rejected member, at most once per case. |
| `submit_coverage` | The model reports the coverage values it found. Never trusted on its own: `validator.py` compares every field to the authoritative source. |
| `write_record` | Saves the verified record with a patient estimate computed by `calculator.py`. Only succeeds after an accepted `submit_coverage`; the model can't pass an amount. |
| `escalate` | Stops and hands the case to the coordinator with a reason and a checklist. |

The model never does arithmetic and never gets the final say on whether a value
is correct. Any mismatch between the model's reading and the source **locks the
case**: nothing is written, and `escalate` is the only tool left. The model also
never sees patient-identifying information. Its brief contains only an
appointment id, payer, procedure codes, and visit date. Name, date of birth, and
member ID are resolved inside the tools. If the model fails to reach a terminal
action within 8 turns, or produces a malformed tool call, the case escalates.

## When the insurer refuses or the evidence conflicts

Two of the three public demo scenarios are deliberately failure cases:

| Scenario | Insurer (fictional) | Outcome | What it shows |
|---|---|---|---|
| `DEMO-A-SUCCESS` | Harborview Dental | **VERIFIED**, $80 estimated patient responsibility | The full happy path: electronic check is incomplete, the simulated call fills the gap, every value passes validation, the record is written. |
| `DEMO-B-REFUSAL` | Northbay Dental | **FLAGGED**, no estimate | A **scripted** representative refusal on the simulated call. The agent escalates instead of guessing. |
| `DEMO-C-CONFLICT` | Harborview Dental | **FLAGGED**, no estimate | A **fault-injection test**: the submitted annual-maximum-remaining value was deliberately set to $1,500 while the source evidence says $1,000. The validator catches the mismatch, locks the case, and it escalates. |

Scenario C is a fault-injection test of the safety guard, run with a scripted
planner. It is **not** evidence of a live model hallucination. It shows what
happens if the model ever reports a value the evidence doesn't support.

## Real vs. simulated

| Component | Status |
|---|---|
| Amazon Bedrock model calls (Claude Haiku 4.5, tool use) | **Real**, in the live demo script (see below) |
| Stedi eligibility API | **Real requests in test mode only**, against Stedi's published test payer (`AMTAS00425`, Stedi's Ameritas dental mock) |
| Insurer phone calls | **Simulated** (`SimulatedPhoneClient`, scripted dialogue). No real carrier is ever called. |
| Phone audio on `/demo` | **Synthesized** with Amazon Polly, rendered from the finished transcript. Presentation only. |
| Validation and patient-estimate math | **Deterministic** Python (`validator.py`, `calculator.py`) |
| Case persistence | **Real** DynamoDB writes (or a local JSON file when running locally) |
| Practice-management write-back | **Mock** in-repo system (`backend/pm_system/`) |
| Public website (`/demo`, dashboard) | **Replay** of 3 recorded synthetic records. It cannot call Bedrock, Stedi, or Polly, and has no write path. |

## Real Bedrock Execution

A real end-to-end run has been completed in the project's AWS environment,
using Claude Haiku 4.5 through Amazon Bedrock (Converse API, tool use) and a
real Stedi **test-mode** eligibility request. The model chose this tool
sequence on its own:

```text
check_eligibility → phone_insurer → submit_coverage → write_record
```

- **`check_eligibility`**: a real HTTPS request to Stedi's test-mode API for
  its published Ameritas dental mock payer.
- **`phone_insurer`**: the simulated insurer call (not a real phone call).
- **`submit_coverage`**: the model's reported values were checked by the
  deterministic validator against the source evidence and accepted.
- **`write_record`**: the patient estimate ($80) was computed in plain Python
  and the synthetic case was written to DynamoDB with its full tool-call
  audit trail.

The Bedrock calls were independently confirmed in CloudTrail (see commit
`82925ca`). The record went to the private `coverage-agent-cases` table, not
the public demo table. The three public `/demo` scenarios are separate
recorded runs produced offline with the deterministic planner, so the public
site never needs live model access.

## Running the Live Bedrock Demo

`backend/scripts/live_bedrock_demo.py` reruns that execution with each step
labeled as it happens (Bedrock decision, Stedi test API, simulated insurer
call, deterministic validator, DynamoDB persistence).

> **Warning:** this makes real, billed Amazon Bedrock calls and a real Stedi
> test-mode API request, and writes one synthetic case to the DynamoDB table
> `coverage-agent-cases`. It refuses to run unless you explicitly confirm.

Requirements:

- Python 3.12 and the backend installed (see [Local setup](#local-setup)).
- An AWS profile with Bedrock model access to Claude Haiku 4.5 in your
  region (default `us-west-2`, model id
  `us.anthropic.claude-haiku-4-5-20251001-v1:0`), and permission to write to
  an existing DynamoDB table named `coverage-agent-cases` in that region. The
  CDK stack in `infra/` does not create this table.
- A Stedi **test-mode** API key. Never use a production key.

Put the key in `backend/.env` (gitignored), never on the command line or in a
commit:

```bash
# backend/.env
STEDI_API_KEY=<your Stedi test-mode key>
STEDI_TEST_MODE=true
AWS_REGION=us-west-2
```

Then, from `backend/` with the virtual environment active:

```bash
AWS_PROFILE=<your-profile> E2E_LIVE_CONFIRM=true STEDI_TEST_MODE=true \
  python scripts/live_bedrock_demo.py
```

Without `E2E_LIVE_CONFIRM=true` and `STEDI_TEST_MODE=true` the script exits
without making any calls.

## AWS services used

- **Amazon Bedrock**: Claude Haiku 4.5 as the agent's planner (Converse API,
  tool use)
- **Amazon DynamoDB**: case records and tool-call audit trail
- **AWS Lambda**: the FastAPI read API (via Mangum)
- **Amazon API Gateway**: HTTP API in front of the Lambda
- **AWS Amplify Hosting**: the Next.js dashboard and `/demo`
- **Amazon Polly**: narrated audio for the simulated phone calls on `/demo`

## Architecture

```text
                         ┌────────────────────────────┐
  (per-case loop)  ─────▶│  agent.py                  │
                         │  - asks Planner for the    │
                         │    next tool               │
                         │  - enforces safety rules   │
                         └─────────────┬──────────────┘
                                       │
                 ┌─────────────────────┼─────────────────────┐
                 ▼                     ▼                     ▼
          Planner                Stedi eligibility     Store
          (BedrockPlanner or     API (270/271,         (DynamoDBStore or
           OfflinePlanner)       test mode)             LocalJSONStore)
                                       │
                                       ▼ (only if the electronic check
                                          is incomplete or unavailable)
                          Simulated insurer phone line
                          (SimulatedPhoneClient; real
                           telephony is not built)
                                       │
                                       ▼
                          Mock practice-management system
                          (write-back with retry on failure)

                                       ▲
                                       │ reads case records
                          FastAPI read API  ◀── Next.js dashboard
                          (/cases, /cases/{id})  (read-only)
```

Every external dependency sits behind a small interface with a real and a
fake implementation, so the agent loop never depends on a concrete AWS or HTTP
client:

- **`Planner`**: `BedrockPlanner` (Amazon Bedrock) or `OfflinePlanner` (a
  deterministic script, used in tests and offline demos).
- **`PayerClient`**: `StediEligibilityClient` (real Stedi calls) or
  `FixtureClient` (saved JSON responses).
- **`Store`**: `DynamoDBStore` or `LocalJSONStore` (used automatically when
  `TABLE_NAME` isn't set, so local runs never need AWS).
- **`PMClient`**: the mock practice-management system, with retry/backoff.

### What's deployed

`infra/` is a CDK stack that deploys a **read-only public demo**: a
`coverage-agent-demo-public` DynamoDB table holding exactly the 3 synthetic
records above, a Lambda running the FastAPI read API behind an API Gateway
HTTP API, and the Next.js dashboard as a static export on Amplify Hosting. It
cannot invoke Bedrock, Stedi, or Polly and has no write path. See
`infra/README.md`.

### Not yet built

- The scheduled production pipeline from `docs/ARCHITECTURE.md` (ECS Fargate,
  EventBridge Scheduler, Secrets Manager, CloudWatch alarms) that would run the
  agent unattended. See `docs/IMPLEMENTATION_PLAN.md` Phase 6.
- Real telephony. `phone/connect_line.py` is an intentionally unimplemented
  placeholder for a future Amazon Connect integration.
- Insurer web-portal automation.
- Medical (non-dental) plan support.

## Tests

- **Backend:** 547 tests passing (`pytest`; live-service tests are marked and
  excluded by default), with 100% branch coverage on `calculator.py` and
  `validator.py`.
- **Frontend:** 149 tests passing (Vitest + React Testing Library).

The guard tests use a deliberately misbehaving fake planner, not just the
well-behaved offline one, to show the safety rules hold even when the model
doesn't cooperate.

## Local setup

Nothing here needs credentials to run locally. The defaults use
`LocalJSONStore`, the offline planner, fixture data, and the simulated phone
line, none of which touch AWS or the internet.

### Backend

Requires Python 3.12.

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pytest
```

Run the API locally (from `backend/`, with the venv active):

```bash
uvicorn coverage_agent.api.main:app --reload --port 8000
```

With `TABLE_NAME` unset in `.env` (the default), the API reads a local JSON
file instead of DynamoDB. To populate it with demo cases:

```bash
python scripts/seed_demo_cases.py
```

### Frontend

Requires Node.js (see `frontend/package.json` for versions).

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000. The dashboard expects the backend API at the URL
set in `.env.local`.

Frontend checks:

```bash
npm run test       # Vitest + React Testing Library
npm run lint       # ESLint
npx tsc --noEmit
npm run build
```

### Environment variables

Both example files contain only placeholders or safe defaults. Never copy a
real value into them.

- **`backend/.env.example` → `backend/.env`**: Stedi, Bedrock/AWS,
  persistence, and practice-management settings. Leave `STEDI_API_KEY`,
  `TABLE_NAME`, and `AWS_PROFILE` unset unless you're exercising the live
  path.
- **`frontend/.env.local.example` → `frontend/.env.local`**: the backend API's
  base URL.

`.env` and `.env.local` are gitignored. Use a Stedi **test-mode** key only, and
use your normal AWS credential chain (`AWS_PROFILE` or `aws configure`) rather
than writing keys into any file in this repo.

## Responsible AI disclosure

- **Synthetic data.** All patient and case data is synthetic. No real patient
  information is used anywhere in this project.
- **Fictional insurers.** The public demo's insurers, **Harborview Dental** and
  **Northbay Dental**, are fictional (see `frontend/src/lib/insurers.ts`). Their
  internal ids (`HARBORVIEW_INCOMPLETE`, `NORTHBAY_UNSUPPORTED`) are our own
  fixture names, not real payer ids. No real carrier logo or branding is used.
- **Scripted phone calls.** Every insurer phone conversation, including the
  representative's refusal in Scenario B, is scripted and simulated.
- **Synthesized voices.** Phone-call audio on `/demo` is synthesized with
  Amazon Polly.
- **No real carrier was called.** No real insurance carrier was contacted by
  phone at any point.
- **Stedi test mode only.** The real Stedi integration uses Stedi's published
  test-mode payer and mock data. Test fixtures and planning docs mention real
  carrier names only where they describe Stedi's own test catalog.
- **The model isn't trusted blindly.** A deterministic validator checks every
  reported value against source evidence before it can be used, and dollar
  amounts are computed in plain code.
- **Escalate, don't guess.** Missing, unclear, or conflicting evidence ends in
  an escalation to the coordinator, never an unsupported estimate.
- **Prototype.** This is a hackathon prototype, not a production system, and
  its output is not a guarantee of insurance coverage. It has not been audited
  or certified for regulatory compliance.

## Repository layout

| Path | What it is |
|---|---|
| `backend/` | Python 3.12 agent core (`src/coverage_agent/`), FastAPI read API, mock practice-management system (`pm_system/`), fixtures, tests, scripts |
| `backend/scripts/live_bedrock_demo.py` | Narrated live Bedrock + Stedi test-mode run |
| `frontend/` | Next.js + TypeScript read-only dashboard and public `/demo` replay (see `frontend/README.md`) |
| `infra/` | AWS CDK app for the read-only public demo stack (see `infra/README.md`) |
| `docs/coverageagentSPEC.md` | Original product spec (a planning document; "built"/"done" language there is aspirational) |
| `docs/REQUIREMENTS.md` | Functional and non-functional requirements |
| `docs/ARCHITECTURE.md` | Target production architecture |
| `docs/IMPLEMENTATION_PLAN.md` | Phased build plan with acceptance criteria |
| `docs/RISKS.md` | Technical risks and mitigations |
| `CLAUDE.md` | Coding standards, safety rules, security constraints, testing requirements |
| `LICENSE` | MIT License |

## Safety rules

See `CLAUDE.md` for the full list. In short: the model never does the
arithmetic, never invents a coverage value, never sees patient-identifying
data, and every number it reports is checked against an authoritative source
before anything is written. Unknown or conflicting information always
escalates to the coordinator.

## Contributing

- Branch off `main` and keep changes scoped to one phase of
  `docs/IMPLEMENTATION_PLAN.md`.
- Write tests first for anything touching `calculator.py`, `validator.py`, or
  the guard logic in `agent.py`.
- Run `pytest`, `ruff check`, `ruff format`, and `mypy` (backend) and
  `npm run test`, `npm run lint`, `npx tsc --noEmit` (frontend) before opening
  a PR.
- Never commit a real API key, AWS credential, or patient-identifying data.

## License

[MIT](LICENSE)
