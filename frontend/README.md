# Coverage Agent — Case Dashboard (Phase 5B)

Read-only Next.js + TypeScript dashboard over the Coverage Agent FastAPI
read API (`backend/src/coverage_agent/api/`). Shows the case list and a
per-case detail view: eligibility outcome, simulated phone verification
outcome, the agent's tool-call timeline, verified benefit fields, a
patient estimate (only when one was actually computed, always labeled
SYNTHETIC DEMO ESTIMATE), and escalation + follow-up checklist when a
case is flagged.

No write path exists from this dashboard — it never calls Bedrock,
Stedi, Polly, or the practice-management system, and never computes or
displays a dollar amount itself.

## Running locally

1. Seed the three demo scenarios (offline, no AWS/Stedi/Polly):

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

3. Start the dashboard:

   ```bash
   cd frontend
   npm install   # first time only
   npm run dev
   ```

4. Open http://localhost:3000 — the three demo scenarios are linked
   directly from the home page.

`NEXT_PUBLIC_API_BASE_URL` (see `.env.local`) controls where the
dashboard looks for the API; defaults to `http://localhost:8000`.

## Testing

```bash
npm run test   # Vitest + React Testing Library
npm run lint   # ESLint
npx tsc --noEmit
npm run build
```
