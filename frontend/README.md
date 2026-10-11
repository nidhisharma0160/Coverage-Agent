# Coverage Agent — Dashboard & Public Demo

Next.js + TypeScript app over the Coverage Agent FastAPI read API
(`backend/src/coverage_agent/api/`). Two things live here:

- **Dashboard** (`/`, `/dashboard`, `/cases/[apptId]`) — case list and a
  per-case detail view: eligibility outcome, simulated phone transcript, the
  agent's tool-call trace, verified benefit fields, a patient estimate (only
  when one was actually computed, always labeled "SYNTHETIC DEMO ESTIMATE"),
  and an escalation + follow-up checklist when a case is flagged.
- **`/demo`** — a three-scenario, step-by-step replay of real recorded case
  records (one VERIFIED, two FLAGGED: an insurer refusal and a model/payer
  field mismatch), with synchronized Polly-narrated audio for the phone-call
  step and Play/Pause/Restart/step-forward controls. Each scenario is clearly
  labeled "Replay of a recorded run — not a live agent invocation"; nothing is
  fabricated where a recording doesn't exist.

No write path exists anywhere in this app — it never calls Bedrock, Stedi,
Polly, or the practice-management system at request time, and never computes
or displays a dollar amount itself (all math comes from the persisted record).

All insurer names shown anywhere in this app are fictional ("Harborview
Dental (HD)", "Northbay Dental (NB)" — see `src/lib/insurers.ts`) and every
phone conversation is simulated and synthesized, never a real call to a
real carrier. An unrecognized payer id always renders as "Insurance
carrier" — never derived from the id string. See the top-level README's
"Responsible AI disclosure" for the full statement.

**Live**: https://main.d267yjufjz1jg9.amplifyapp.com (see `infra/README.md`
for what's actually deployed and what it can't do).

## Running locally

1. Seed the demo scenarios (offline, no AWS/Stedi/Polly):

   ```bash
   cd backend
   source .venv/bin/activate
   python scripts/seed_demo_cases.py
   ```

2. Start the backend API:

   ```bash
   # from backend/, venv active
   uvicorn coverage_agent.api.main:app --reload --port 8000
   ```

3. Start the frontend:

   ```bash
   cd frontend
   npm install   # first time only
   cp .env.local.example .env.local   # if you haven't already
   npm run dev
   ```

4. Open http://localhost:3000.

`NEXT_PUBLIC_API_BASE_URL` controls where the app looks for the API —
`.env.local` defaults it to `http://localhost:8000` for local dev.
**This value is inlined into the JS bundle at build time, not read at
runtime** — a production build must have the real API URL set *before*
`next build` runs (`.env.production`, committed, is the fallback default;
but a developer's own `.env.local` takes precedence over it per Next.js's env
load order, so a real deployment build should export
`NEXT_PUBLIC_API_BASE_URL` explicitly in the shell to guarantee it wins — see
`infra/README.md`'s deployment steps). Getting this wrong produces no build
error; it fails silently in the browser, which is exactly what `src/lib/
api.test.ts` now regression-tests for.

## Testing

```bash
npm run test       # Vitest + React Testing Library
npm run lint       # ESLint
npx tsc --noEmit
npm run build      # static export (output: "export") to out/
```

## Audio assets (`/demo`)

`public/audio/<scenario-slug>/manifest.json` + MP3s, committed to the repo —
not generated at build time. Scenario C's spoken dialogue is byte-identical to
Scenario A's (except one never-synthesized SYSTEM line), so its manifest
reuses Scenario A's MP3s via absolute paths instead of duplicating them;
Scenario B does the same for its one shared line. See `infra/README.md`'s
"`/demo` audio" section before generating any new line — new Polly synthesis
requires explicit approval per `CLAUDE.md`.
