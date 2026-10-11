# Coverage Agent — Public Demo Deployment

**Status: deployed.** Live at:

- Dashboard/demo: https://main.d267yjufjz1jg9.amplifyapp.com (`/demo` for the
  three-scenario replay)
- API: https://vj13ynhba8.execute-api.us-west-2.amazonaws.com
- Amplify app id `d267yjufjz1jg9`, branch `main`, AWS account `226970430055`,
  region `us-west-2`, DynamoDB table `coverage-agent-demo-public`.

This is **demo/presentation infrastructure only** — a separate, much smaller
thing than the production pipeline `docs/ARCHITECTURE.md`/
`docs/IMPLEMENTATION_PLAN.md` Phase 6 describes (ECS Fargate + EventBridge
Scheduler running the live agent against real Bedrock/Stedi on a schedule),
which has not been built. Any further `cdk deploy`/`destroy` against this
stack still requires explicit approval — see `CLAUDE.md`.

This is a **read-only public demo** of the dashboard over exactly three
approved synthetic scenarios. It does not run the agent, and cannot invoke
Bedrock, Stedi, or Polly, or write anything back — see "What this does not
expose" below.

## Architecture

```
Browser ──▶ AWS Amplify Hosting (static Next.js export)
              │
              └──▶ API Gateway HTTP API ──▶ Lambda (FastAPI via Mangum)
                                                  │
                                                  └──▶ DynamoDB
                                                       (coverage-agent-demo-public,
                                                        read-only grant, 3 records only)
```

- **Frontend**: Next.js static export (`output: "export"`) on Amplify Hosting,
  manually deployed (no GitHub connection, no CI build — Amplify never runs
  `next build`; you build locally and upload the `out/` directory).
- **Backend**: the exact same FastAPI app (`coverage_agent.api.main.app`) used
  locally, wrapped by Mangum (`coverage_agent.api.lambda_handler.handler`) and
  run on Lambda behind an API Gateway **HTTP API** (cheaper than a REST API).
- **Data**: a dedicated DynamoDB table, `coverage-agent-demo-public` — never
  the real `coverage-agent-cases` table the live agent writes to — seeded with
  exactly the three approved scenarios by `scripts/seed_demo_public_table.py`.

## What this does not expose

- No endpoint calls Bedrock, Stedi, or Polly. `api/main.py`'s entire import
  graph is `config`, `models`, `store` — it never imports `planner.py`,
  `payer_client.py`, `phone/*`, `pm_client.py`, or `agent.py`. There is no code
  path in this Lambda that could construct a `BedrockPlanner`, `StediClient`,
  or `PhoneClient`, configured or not.
- No write path. The API exposes only `GET /health`, `GET /cases`,
  `GET /cases/{appt_id}`. The Lambda's IAM role is granted only
  `dynamodb:GetItem`/`Query`/`Scan`/`BatchGetItem`/`DescribeTable` on the demo
  table — no `PutItem`/`UpdateItem`/`DeleteItem`, no wildcard resource.
- Only three records are ever visible, enforced twice: the demo table is
  seeded with only those three, *and* the Lambda's `PUBLIC_DEMO_APPT_IDS`
  allowlist filters any response to just those IDs — so even an accidental
  extra record in the table would still never be served publicly.
- No secrets. `STEDI_API_KEY`/`STEDI_TEST_MODE`/`AWS_PROFILE` are not set in
  the Lambda's environment at all.

## Prerequisites

- AWS CDK CLI (no global install needed — commands below use `npx aws-cdk@2`)
- Python 3.9+ for the CDK app itself (not the Lambda runtime, which is pinned
  to Python 3.12 independently)
- Node.js/npm for the frontend build
- AWS profile `coverage-agent-dev` configured locally (region `us-west-2`)

## One-time setup

```bash
cd infra
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./build_lambda.sh          # pip-installs the Lambda's deps into .lambda_build/
```

```bash
cd infra && source .venv/bin/activate
AWS_PROFILE=coverage-agent-dev npx aws-cdk@2 bootstrap   # once per account/region
```

## Deploy (requires your explicit go-ahead — not run yet)

Two-step order, because the API URL and the Amplify URL depend on each other:

**1. Deploy the backend stack first** (DynamoDB + Lambda + API Gateway + the
Amplify *app* resource, with a CORS placeholder):

```bash
cd infra && source .venv/bin/activate
AWS_PROFILE=coverage-agent-dev npx aws-cdk@2 deploy
```

Note the `ApiUrl` and `AmplifyAppId`/`AmplifyDefaultDomain` outputs.

**2. Seed the three approved scenarios** into the new table:

```bash
cd backend && source .venv/bin/activate
AWS_PROFILE=coverage-agent-dev python scripts/seed_demo_public_table.py
```

**3. Build the frontend locally**, pointed at the real API URL:

```bash
cd frontend
NEXT_PUBLIC_API_BASE_URL="<ApiUrl output>" npm run build
```

The explicit shell env var is required, not optional: Next.js's env file
precedence puts a developer's own `.env.local` (meant for local dev against
`localhost:8000`, see `src/lib/api.ts`) ABOVE `.env.production`, so
`.env.production` alone is only a fallback for a machine with no
`.env.local` present — it will not override a developer's local file. The
explicit shell var is `process.env`, which outranks every dotenv file and
always wins.

**3a. Verify the build actually baked in the real API URL** before
deploying anything — a passing `next build` and passing unit tests do not
prove this, since `NEXT_PUBLIC_*` values are inlined into the bundle at
build time with no runtime fallback:

```bash
grep -rL "<ApiUrl output>" frontend/out/_next/static/chunks/*.js >/dev/null && \
  echo "FAIL: some chunks are missing the API URL" || echo "ok, but also check for localhost:"
grep -rl "localhost" frontend/out/_next/static/chunks/*.js && \
  echo "FAIL: build still contains a localhost reference" || echo "ok: no localhost in bundle"
```

**4. Upload the static build to Amplify** (manual/zip deploy — no Git
connection):

```bash
cd frontend/out && zip -r ../build.zip .
aws amplify create-deployment \
  --app-id <AmplifyAppId output> --branch-name main \
  --profile coverage-agent-dev --region us-west-2
# use the returned jobId + zipUploadUrl to upload build.zip, then:
aws amplify start-deployment \
  --app-id <AmplifyAppId output> --branch-name main --job-id <jobId> \
  --profile coverage-agent-dev --region us-west-2
```

**5. Tighten CORS** now that the real Amplify domain is known — redeploy the
backend stack with it:

```bash
cd infra && source .venv/bin/activate
CORS_ALLOWED_ORIGIN="<AmplifyDefaultDomain output>" \
  AWS_PROFILE=coverage-agent-dev npx aws-cdk@2 deploy
```

## Public URL verification plan

1. `curl <ApiUrl>/health` → `{"status":"ok"}`.
2. `curl <ApiUrl>/cases` → exactly 3 records, all `appt_id` in
   `{DEMO-A-SUCCESS, DEMO-B-REFUSAL, DEMO-C-CONFLICT}`.
3. `curl <ApiUrl>/cases/E2E-LIVE-D-anything` (a known real-agent appt_id, if
   you know one) → `404`, confirming the allowlist holds even by guess.
4. Open `<AmplifyDefaultDomain>` in a browser: case list loads, all three
   scenarios render (one VERIFIED, two FLAGGED), no patient estimate on either
   FLAGGED case, provenance labels ("SIMULATED INSURER CALL",
   "SYNTHETIC DEMO ESTIMATE") visible.
5. `curl -I <ApiUrl>/cases -H "Origin: https://evil.example.com"` → response
   should **not** include an `Access-Control-Allow-Origin` header for that
   origin (CORS restricted to the real Amplify domain only).

## Cleanup / rollback

```bash
cd infra && source .venv/bin/activate
AWS_PROFILE=coverage-agent-dev npx aws-cdk@2 destroy
```

This removes the Lambda, API Gateway, Amplify app, and the DynamoDB table
(`RemovalPolicy.DESTROY` — intentional, since the table only ever holds
synthetic demo data). Nothing in this stack touches the real
`coverage-agent-cases` table, so destroying this stack never affects the
live agent's data.

To roll back a bad frontend deploy without touching infrastructure, just
re-run step 3–4 with the previous build, or use the Amplify console's
"redeploy this version" on a prior job.

## Known limitation

The actual response-shape of the three demo records (one VERIFIED from
`HARBORVIEW_INCOMPLETE`, two FLAGGED — one from `NORTHBAY_UNSUPPORTED`, one
also from `HARBORVIEW_INCOMPLETE`) was produced by `scripts/seed_demo_cases.py`
offline, locally, and re-created by `scripts/seed_demo_public_table.py` against
the new table — both are deterministic/offline and produce identical output
each run, so there's no drift risk between the local dashboard dev experience
and the public one. These are our own synthetic fixture identifiers, displayed
in the UI as the fictional carriers "Harborview Dental (HD)" and "Northbay
Dental (NB)" — see `frontend/src/lib/insurers.ts` and the Responsible AI
disclosure in the top-level README.

## Carrier-name migration (pending approval, not yet applied)

The three live public records were originally seeded using real-carrier-
shaped payer ids (`METLIFE_INCOMPLETE`, `DELTA_UNSUPPORTED`). A Responsible
AI cleanup renamed these to fictional ids (`HARBORVIEW_INCOMPLETE`,
`NORTHBAY_UNSUPPORTED`) everywhere in the codebase and in a fresh local
seed — but **the live public table itself has not been migrated yet**.
`scripts/migrate_public_demo_carriers.py --dry-run` (read-only, already
run and verified against the live table) shows the exact, narrow diff;
`--apply` (not yet run) backs up the three records, applies the same diff
with an optimistic-concurrency conditional write, and verifies the result;
`--rollback <backup path>` restores from that backup. See that script's
module docstring for the full design.

## `/demo` audio (Amazon Polly)

`/demo` replays all three scenarios with synchronized audio for the phone-call
step. Audio assets live in `frontend/public/audio/<scenario-slug>/` (one
`manifest.json` + MP3s per scenario, committed to the repo — not generated at
build or deploy time). Scenario C's dialogue is byte-identical to Scenario A's
except one SYSTEM line (never synthesized), so its manifest reuses Scenario
A's MP3s via absolute `/audio/demo-a-success/...` paths instead of duplicating
them; Scenario B reuses Scenario A's one shared disclosure line the same way
and has one MP3 of its own (`demo-b-refusal/line-03-representative.mp3`). All
synthesis used `PollySpeechAdapter` (Joanna/Matthew, neural engine,
`us-west-2`) against synthetic, non-PHI dialogue only — see `CLAUDE.md`'s
Polly rules before generating any additional line.
