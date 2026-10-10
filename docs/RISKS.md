# Coverage Agent — Technical Risks

Status: most of the plan in `IMPLEMENTATION_PLAN.md` through Phase 5/7/9 is now
built (see that file's checkboxes); the risks and mitigations below were
written forward-looking and have, in practice, mostly held — e.g. risk #5
(safety-guard bypass) is why the guard layer has dedicated tests against a
misbehaving fake planner, and risk #6 (secrets/data handling) is why no real
credential has ever entered git history (verified before each push). Risk #7's
"offline path is a complete fallback" held true: the production ECS/EventBridge
pipeline (Phase 6) was never built, and the public demo instead ships a
read-only, pre-recorded 3-scenario surface — see `infra/README.md`.

## 1. Stedi response parsing (highest risk — flagged explicitly in spec §9)
**Risk:** Stedi's 271 response is a flat `benefitsInformation` array where payers
choose which codes to include. `A` (coinsurance), `C` (deductible), `F`
(limitations/annual max), and `I` (non-covered) lines can be missing, repeated, or
shaped differently per payer (Cigna vs. MetLife vs. Ameritas). A parser built
against one mock may silently misread another.
**Mitigation:**
- Build `validator.extract_authoritative()` against *multiple* real Stedi dental
  mocks (Cigna, Cigna+procedure code, MetLife, UnitedHealthcare, Ameritas, Anthem
  BCBS CA) before trusting it on any one.
- Treat "field missing" as a first-class outcome (routes to phone), never as zero
  or null defaulting to a dollar value.
- Unit test each mock's raw JSON as a fixture, independent of live API access, so
  parsing regressions are caught without network calls.
- Service type code `35` (dental) vs `40` (oral surgery) is itself unresolved for
  real payers — don't claim either is correct; make it configurable per payer.

## 2. Model tool use (Bedrock Converse)
**Risk:** the model may call tools out of order, hallucinate a tool argument,
loop without reaching a terminal action, or — the most dangerous case — report a
plausible-looking but wrong `submit_coverage` value with false confidence.
**Mitigation:**
- Every safety rule lives in code (`agent.py` guards), never in prompt instructions
  alone — the model is *never* the last line of defense (NFR-Safety-1/2).
- Test the guard layer against a deliberately misbehaving fake planner before
  wiring up the real model (Phase 1), so guard correctness doesn't depend on the
  model behaving.
- 8-turn cap converts non-termination into escalation, not an infinite loop or a
  hung process.
- `submit_coverage` is structurally incapable of writing a dollar amount directly
  to a record — it only produces a claim that gets validated, and `write_record`
  takes no amount parameter at all.

## 3. Insurer phone simulation
**Risk:** a simulated phone line that's "too easy" would make the read-back
safety story look good without proving anything; conversely, overly fragile
extraction logic could make every phone case fail regardless of correctness.
**Mitigation:**
- Script simulated calls to deliberately include the failure modes spec §11
  lists (misheard numbers, 45+ minute holds, refusals, dead ends, drops, unclear
  answers) as first-class fixtures, not just the happy path.
- Treat `connect_line.py` (real telephony) as an explicit unimplemented
  placeholder — never let the simulated line's success imply real-telephony
  readiness. State this plainly in demo materials (spec §16/§17 already mandate
  this; carry it into code comments/README too).
- Legal exposure (recording-consent law by state, insurer policies on automated
  callers, BAAs for PHI) is real for actual telephony and explicitly out of scope
  here — synthetic data and a mock line sidestep it, but real telephony in a later
  phase would need legal review before any live call to a real insurer.

## 4. Coverage/patient-portion calculations
**Risk:** dental vs. medical math differs (annual maximum vs. out-of-pocket
maximum), and the two-plan case (medical-then-dental) is explicitly not fully
specified — a bug here directly produces a wrong dollar figure shown to a patient.
**Mitigation:**
- TDD per `IMPLEMENTATION_PLAN.md` Phase 1: tests for deductible/coinsurance/
  annual-max combinations written before the implementation.
- Keep medical plan math out of MVP scope entirely (Phase 8, stretch) rather than
  ship an under-tested version under deadline pressure.
- When two plans apply, compute against the first plan only and explicitly label
  the estimate as partial ("second plan may reduce this") rather than attempting
  coordination-of-benefits math — matches spec §6 exactly.

## 5. Safety-guard bypass
**Risk:** a future code change (e.g., a convenience refactor) accidentally lets a
tool call skip a guard — e.g., `write_record` gains an optional amount parameter
"just for testing" that leaks into a real path.
**Mitigation:**
- Guards are structural (missing parameters, interface contracts), not just
  runtime checks, wherever possible.
- Every guard in the enforcement map (`ARCHITECTURE.md` §4) has a dedicated test
  that fails loudly if the guard is weakened.
- Code review checklist (see `CLAUDE.md`) explicitly calls out any change to
  `agent.py`, `calculator.py`, or `validator.py` as requiring a safety-rule
  cross-check against spec §10 before merge.

## 6. Secrets and data handling
**Risk:** committing a Stedi key or AWS credential, or using real patient data in
a fixture "just for a quick test."
**Mitigation:**
- `.gitignore` excludes `.env` and any credential-shaped file by default.
- `.env.example` contains only placeholder values.
- Deployed secrets come from AWS Secrets Manager; local dev uses `.env` which is
  never committed.
- Project rule (enforced by convention and code review): synthetic data only, no
  exceptions, anywhere in the repo including fixtures and tests.

## 7. Timeline risk
**Risk:** the original spec's calendar (Oct 5–11) targets a hackathon deadline;
building from zero compresses an already tight schedule.
**Mitigation:**
- Phase gating (`IMPLEMENTATION_PLAN.md`) ensures the offline, zero-AWS-dependency
  path (Phases 1–2) is a complete, demoable fallback on its own, so live-service
  risk (Stedi/Bedrock/DynamoDB surprises, Phases 3–4) never blocks having *something*
  to show.
- Medical plan support and the frontend dashboard are explicitly deprioritized
  (Phases 7–8) relative to the core safety/verification loop.

## 8. Competitive/positioning risk (non-technical, noted for completeness)
Existing products (Prosper AI, Infinitus, Overjet, Pearl) already do phone or
electronic verification. Risk is overclaiming novelty. Mitigation: the writeup
should lead with Stedi as the real external tool, and differentiate on medical/
dental routing + guarded tool use + checklist handoff, not on telephony realism —
already the correct framing per spec §12.
