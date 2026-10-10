# Coverage Agent: Spec (v4)

Status as of Mon Oct 5, evening. Deadline: Oct 11, 11:59 AM PT (2:59 PM ET).

**One line:** every week, an AI agent verifies insurance benefits for an oral surgery practice's upcoming cases, using electronic eligibility first and phone calls to the insurer for the hard ones, writes finished records into the practice system, and hands the coordinator only the cases it cannot stand behind.

## Contents

1. Decision
2. The person
3. Goal
4. How it works: the tiers (the story)
5. Scope
6. Which plan to check: routing rules
7. Insurers and software
8. Architecture (for the developer)
9. Stedi: the tool we did not build (for the developer)
10. Rules the agent follows
11. Failure handling
12. Existing products
13. Hackathon requirements check
14. Honest gaps
15. Build plan
16. Demo plan (3 minutes)
17. Demo tips
18. Risks
19. Sources

---

## 1. Decision

The coordinator does about 75% of her benefit checks by phone, waits about 15 minutes on hold per call, and makes 20 or more calls a day. That is roughly 5 hours a day on hold (20 x 15 minutes), about 25 hours a week, before anyone speaks to her. An API-only agent would cover about a quarter of her checks, so the agent makes the phone calls itself. Electronic eligibility stays as the first and cheapest step wherever a payer offers it.

**Why we are not building a call-script copilot instead.** A tool that prepares a script and waits for a human to call is a pipeline where a human still does the last step, which the hackathon rules exclude. We keep one idea from it: when the agent escalates, it hands over a short checklist of exactly what is still unanswered.

## 2. The person

**Who:** the insurance and treatment coordinator at a three-surgeon oral surgery practice.

**Task today:** every week she verifies dental benefits for next week's surgical cases (extractions, wisdom teeth, bone grafts, implants), mostly by calling insurers, then works out what the patient will owe and enters it in the practice management system. That number drives the pre-op estimate and deposit.

**Her numbers (as reported by her, not measured):** about 75% of checks by phone, typical hold 15 minutes, at least 20 calls a day.

**Still to confirm with her:** the routing rules in section 6, the insurers she calls most (section 7), her practice software, and what share of her cases bill medical vs dental.

## 3. Goal

She does not start anything. On Monday morning the agent has already run. She opens the practice system and finds finished records, and handles only the exception list. Each record has coverage status, remaining deductible, coinsurance, annual maximum remaining, the patient's expected portion, and for phone checks a call reference number and a transcript she can audit. Each exception has a plain-language reason and a short checklist for her follow-up.

## 4. How it works: the tiers (the story)

The agent tries the cheapest channel first and only moves down when that channel fails. Most of the week's work is finished before a phone ever rings.

```
All of next week's cases
   |
   v
TIER 1  Electronic eligibility (Stedi)          no call, seconds per case
   |   no API, API down, garbage, or incomplete answer
   v
TIER 2  The agent phones the insurer            menu, hold, rep, read-back, call reference
   |   refusal, 45 min hold, dead end, unclear answer, model/payer disagreement
   v
TIER 3  The coordinator                         only the exceptions, with a checklist
```

| Tier | Typical practice (estimate, see note) | This practice (her report) | Handled by | Status |
|---|---|---|---|---|
| 1. Electronic eligibility / practice system | about 55% | about 25% | Stedi API, Bedrock reads, code checks | Built; live run still to do |
| 1b. Insurer web portal | about 25% | not asked | Browser automation | Not built. Say "portals are next" |
| 2. Phone (IVR menu plus a representative) | about 20% | about 75% | Voice agent | Built against a simulated insurer line; real telephony not built |
| 3. Human | the exceptions | the exceptions | Coordinator | Exception list with checklist |

*Note on the "typical practice" column:* it comes from a chart someone produced with the footer "not a directly measured national oral-surgery statistic". Treat it as a hypothesis, not a fact. Use her numbers in the writeup. Her practice is phone-heavy, which is exactly why the phone tier is the point of this project. Portal checks are a third channel we do not automate.

**What "automated" means here, in four parts**
1. **It runs without her.** A weekly schedule (Amazon EventBridge Scheduler) starts the run. The schedule is described, not deployed yet.
2. **A model chooses the route.** Amazon Bedrock decides which tool to call next for each case (section 8). Code enforces the safety rules around every call, so the model never has the last word on a number.
3. **It finishes the job.** It calculates the patient's portion in code and writes the record into the practice system. Nobody retypes anything.
4. **It only escalates what it cannot stand behind,** with the reason and a checklist.

## 5. Scope

**In scope**
- Weekly run over next week's cases
- Electronic eligibility through Stedi where a payer supports it
- Phone calls to the insurer when there is no API, the API fails, or the API answer is incomplete
- On each call: navigate the phone menu, wait on hold, disclose it is an automated assistant, ask for each benefit, read every number back for the rep to confirm, collect a call reference number
- Patient portion calculation in code (deductible, coinsurance, annual maximum)
- Write-back to the practice management system
- Exception list with a plain-language reason and a follow-up checklist per flagged case
- A trace of which tools the agent chose, kept on every record

**Out of scope (stated in the writeup)**
- Insurer web portals (browser automation), prior authorization, waiting periods, procedure frequency limits, secondary insurance
- Medical plans are designed (section 6) but not built
- Real calls to real insurers with real patient data (the demo uses a simulated insurer line and synthetic patients)

## 6. Which plan to check: routing rules (best guess, she must confirm)

An oral surgery office bills some procedures to medical insurance, some to dental, and some to both. The agent does not guess: it looks the procedure up in this rule table. A procedure not in the table is flagged for the coordinator. **Not built yet.**

| Procedure group | Example codes (confirm) | Plans to check, in order | Support |
|---|---|---|---|
| Simple and surgical extractions of erupted teeth | D7140, D7210 | Dental only | Sources agree |
| Dental implants and the bone grafts around them | D6010, D7953 | Dental only. If excluded, flag for a self-pay estimate | Sources agree; many plans exclude implants |
| Soft tissue work: frenectomy, tooth exposure, tissue grafts | D7960, D7280 | Dental only | Sources agree |
| Impacted wisdom teeth WITH a documented problem (infection, cyst, nerve involvement, repeated gum infection) | D7220 to D7241, plus ICD-10 diagnosis | Medical first, then dental | Sources differ; medical needs a diagnosis, and some plans require a medical denial before dental pays |
| Impacted wisdom teeth with NO documented problem | D7220 to D7241 | Dental first. Check medical only if the dental plan requires a medical denial | Sources differ |
| Jaw and facial trauma repair | CPT (from her fee schedule) | Medical only | Sources agree |
| Corrective jaw surgery, TMJ, sleep apnea jaw surgery | CPT | Medical only. Flag that prior authorization may apply (out of scope) | Sources agree |
| Biopsies and pathology (cysts, tumors) | D7285, D7286, CPT | Medical first, then dental | Sources list as medical |
| Bone grafting that is medically necessary (trauma, cancer, pathology) | CPT or D79xx | Medical first, then dental | Sources say "either" |
| Abscess drainage | D7510 | Medical first, then dental | My guess, not sourced |

**When two plans apply:** the estimate is calculated against the first plan only, and the record says "second plan may reduce this." Coordination of benefits is out of scope.

**What each plan type needs from the insurer**
- Dental: active, covered, deductible remaining, plan percent, annual maximum remaining.
- Medical: active, covered, copay, deductible remaining, coinsurance, out-of-pocket maximum remaining. The patient's cost is capped by the out-of-pocket maximum (there is no annual maximum on what a medical plan pays).

## 7. Insurers and software (working assumptions, confirm with her)

I found no source broken down for oral surgery offices specifically. These come from overall market data.

**Medical insurers to build around**
- Blue Cross Blue Shield plans (combined 43% of commercial coverage, leading 84% of metro areas), with the plan name depending on her state (for example Anthem or Health Care Service Corp brands)
- UnitedHealthcare (16% nationally), Aetna/CVS (12%), Cigna (9%), Elevance/Anthem (12%)
- Humana, if she sees many Medicare Advantage patients (19% of that market; UnitedHealth is 30%)
- Shares are the AMA's 2024 figures for commercial coverage.

**Dental insurers to build around**
- Delta Dental (says it serves more than 78 million people), MetLife, Cigna, Aetna, Guardian, United Concordia
- Rankings I found are old (2011 and 2017) and cover dental overall.

**Demo payers:** see section 9. Stedi's test mode has dental mock requests for Cigna, MetLife, UnitedHealthcare, Ameritas and Anthem BCBS of California, so the live electronic demo should use those. Delta Dental has no Stedi mock, which makes it a natural "no electronic answer, so phone" payer in the demo.

**Practice software**
- Best guess: **WinOMS** (a Carestream Dental product, per a software listing), described by one industry guide as long the most widely installed and by another as one of the most established oral surgery systems.
- Close second: **OMSVision** (Henry Schein One), built with input from oral surgeons' professional association (AAOMS).
- Others in the market: DSN, Sensei Cloud, CareStack, Dolphin, and general dental systems such as Dentrix and Open Dental.
- There are no independent market share numbers. The guides I found are published by vendors that sell competing products. The easy check is the name on her screen.
- For the writeup: "oral surgery practice management software (for example WinOMS or OMSVision)."

## 8. Architecture (for the developer)

**Repo layout** (`coverage-agent/`)

| Path | What it is |
|---|---|
| `coverage_agent/agent.py` | The loop and the guards. Runs a case: asks the planner for the next tool, runs it, repeats up to 8 turns |
| `coverage_agent/planner.py` | `BedrockPlanner` (Amazon Bedrock Converse with tool use) and `OfflinePlanner` (a script, not a model, so the demo runs with no AWS) |
| `coverage_agent/payer_client.py` | `StediClient` (live) and `FixtureClient` (saved responses, offline) |
| `coverage_agent/validator.py` | Pulls authoritative values from the payer's raw fields and compares them to the model's reading |
| `coverage_agent/calculator.py` | Patient portion math. The model never does arithmetic |
| `coverage_agent/phone/` | Phone verifier, extraction, simulated insurer line, and the `ConnectLine` placeholder for real telephony |
| `coverage_agent/followup.py` | Builds the coordinator's checklist for each kind of escalation |
| `coverage_agent/store.py` | DynamoDB (or local JSON when no table is set) |
| `coverage_agent/pm_client.py`, `pm_system/` | Write-back client with retries, and our mock practice system |
| `fixtures/`, `appointments.json` | Saved payer responses, simulated phone scripts, 14 synthetic cases |
| `tests/test_agent.py` | 26 tests, including a misbehaving fake model |

**The tools the model can call**

| Tool | What it does | Who built the thing behind it |
|---|---|---|
| `check_eligibility` | Calls Stedi (270/271). Returns raw benefit lines, or an error kind: transient, garbage, unsupported, rejected | Stedi (not us) |
| `phone_insurer` | Phone verifier: dial, menu, hold, disclose, ask 5 questions, read back, call reference | Ours; telephony simulated for now |
| `submit_coverage` | The model reports what it read. Code checks it field by field | Ours |
| `write_record` | Code calculates the patient's portion and writes to the practice system | Ours (mock system) |
| `escalate` | Hands the case to the coordinator with a reason and checklist | Ours |

**Guards in code (the model chooses the route, code decides what is allowed)**
- `submit_coverage` is compared field by field to the payer's raw fields (or the rep-confirmed phone values). One mismatch locks the case: nothing is written and the only way out is `escalate`.
- The model never supplies a dollar amount. `write_record` takes no amount.
- No phone call before `check_eligibility` was tried. No phone call after a rejected lookup. At most one phone check per case.
- `write_record` only works after an accepted `submit_coverage`. If the data is incomplete and the phone has not been used, it is refused and the model must phone first.
- The model's brief contains only appointment id, payer, procedure and visit date. Names, birth dates and member IDs are looked up by the tools and never sent to the model.
- A model error, or a case with no terminal tool call within 8 turns, becomes an escalation.

**Configuration (environment variables)**

| Variable | Use |
|---|---|
| `STEDI_API_KEY` | Stedi key (test key for the demo) |
| `CLINIC_NPI`, `CLINIC_NAME` | Provider identity sent to Stedi. NPI must pass the check-digit test |
| `PHONE_ONLY_PAYERS` | Comma list of payer IDs that skip electronic eligibility |
| `BEDROCK_MODEL_ID`, `AWS_REGION` | Bedrock model (default `us.anthropic.claude-sonnet-4-5-20250929-v1:0`) and region. Model access must be enabled in the Bedrock console |
| `TABLE_NAME` | DynamoDB table, partition key `appt_id` (string) |
| `PM_URL` | Practice system base URL |

**Run commands**
- `python -m coverage_agent --trace` runs offline (scripted planner, saved responses, simulated insurer line) and prints each case's tool calls.
- `python -m coverage_agent --live --trace` uses real Stedi and Bedrock, and DynamoDB if `TABLE_NAME` is set. Phone cases use the **simulated** insurer line (this is the hybrid mode). `--real-phone` switches to the telephony adapter, which is not built.
- `--stedi-fault A4=garbage` and `--stedi-fault A5=timeout` (repeatable) inject a failure into the real Stedi client for one appointment. Also settable as `STEDI_FAULTS="A4=garbage,A5=timeout"`. The request is still built and sent; the response is replaced, so the failure goes through the same retry and parsing code as a real one. The record says "(injected fault for the demo)".
- `--inject-wrong-reading A6:annual_max_remaining=1500` changes the model's reading for one appointment (works with live Bedrock). The record says "(wrong reading injected for the demo)".
- The synthetic phone cases (A4, A5, A10 to A14) need the saved phone scripts in `fixtures/phone/`. Stedi mock patients have no phone script, so a mock patient that falls to the phone flags "no phone line is set up".

## 9. Stedi: the tool we did not build (for the developer)

**What it is:** [Stedi](https://www.stedi.com) is a healthcare clearinghouse with APIs. Its real-time eligibility API takes a patient and payer and returns the payer's benefits in JSON (a "271" response to a "270" request). It is the third-party tool the hackathon requires, so the demo has to show real calls to it.

**Links**
- [Stedi home](https://www.stedi.com)
- [JSON eligibility check API reference](https://www.stedi.com/docs/healthcare/api-reference/post-healthcare-eligibility) (the endpoint our code uses)
- [Eligibility mock requests](https://www.stedi.com/docs/healthcare/api-reference/mock-requests-eligibility-checks) (the exact request bodies that work in test mode)
- [Redesigned eligibility API announcement](https://www.stedi.com/blog/introducing-our-redesigned-json-real-time-eligibility-check-api)
- [Test API keys](https://www.stedi.com/changelog/introducing-test-api-keys-for-select-apis)
- [Dental mock with a CDT procedure code](https://www.stedi.com/changelog/test-mode-new-mock-eligibility-check-with-cdt-procedure-code)

**Key facts (from Stedi's docs, checked Oct 5)**
- **Endpoint we use:** `POST https://healthcare.us.stedi.com/2024-04-01/change/medicalnetwork/eligibility/v3` with header `Authorization: Key <your key>`. This is the older JSON endpoint. Stedi says it is **not deprecated**. A redesigned endpoint exists at `POST https://healthcare.us.stedi.com/2026-06-01/eligibility-check`. It groups benefits into typed objects (`statuses`, `coPayment`, `coInsurance`, `deductible`) with spelled-out values instead of codes like `1` or `A`. Same price. **Stay on the older one** unless you have spare time: our `validator.py` reads its code-based `benefitsInformation` list.
- **Test API key:** in a Stedi account, go to API keys (developer settings) and create a key in **Test** mode. Test keys only work for eligibility checks, only with Stedi's published mock requests, and are free. No real patient data or payer is touched. Responses include `"applicationMode": "test"`.
- **Mock requests need exact values.** Stedi says you must use the exact subscriber values from the mock. Provider NPIs must pass check-digit validation. Copy the request bodies from the mock requests page above (they are in collapsible sections).
- **Dental mocks:** Ameritas, Anthem BCBS of California, Cigna, Cigna with a procedure code, MetLife, UnitedHealthcare. **Dental checks use service type code `35`.** Medical checks use `30`.
- **Error mocks for the failure demo:** AAA codes 42 (unable to respond), 43 (invalid provider), 72 (invalid or missing subscriber ID), 73 (invalid subscriber name), 75 (subscriber not found), 79 (invalid participant identification).
- **Response shape:** a `benefitsInformation` array. Each item has a `code` (`1` active, `6`/`7`/`8` inactive, `A` coinsurance, `C` deductible, `F` limitations such as annual maximum, `I` non-covered), optional `timeQualifierCode` (`29` = remaining), `benefitAmount`, `benefitPercent`, and `inPlanNetworkIndicatorCode`. Payers decide which items they return, so any can be missing. Errors come back in an `errors` array as AAA codes.
- **The 271 is often incomplete.** That is the reason the agent phones when `coinsurance` or `active` is missing.

**Gaps between our code and Stedi test mode (the developer must close these)**
1. **Service type code.** `models.py` defaults to `"40"` (oral surgery). Stedi's dental mocks accept only `35`. Use `35` for mock runs. Whether real payers answer better to `35` or `40` for oral surgery is an open question; do not claim either.
2. **Payer IDs.** Our fixtures use placeholders like `DELTA`. Stedi's `tradingPartnerServiceId` is a real payer ID or Stedi payer ID from their payer list. Use the IDs shown in each mock request.
3. **Subscriber values.** Our synthetic patients (Maria Lopez, etc.) will not work live. For the live electronic scenes, use the exact mock subscriber, DOB and member ID from Stedi's pages, in a separate `appointments.live.json`.
4. **Response shapes.** Run each mock through `validator.extract_authoritative` and look at the result. Fix any mismatch in how `A`, `C`, `F` and `I` lines are read for dental. This is the first thing that could break.
5. **What test mode cannot show.** Garbage responses and timeouts do not come from Stedi. Show real Stedi failures with the AAA error mocks (42 for "payer unable to respond", 75 for "subscriber not found"). For garbage and timeout use `--stedi-fault` (section 8), which sends the real request and replaces the response inside the real client. Say on screen that these two are injected.
6. **Production is a different step.** Real checks need a production key and payer enrollment with Stedi. The demo does not.

## 10. Rules the agent follows

1. The agent says it is an automated assistant at the start of every call. If the rep will not continue, it hangs up and flags the case.
2. It shares only what is needed: member ID, patient name, date of birth, procedure code.
3. Every number is read back, and the rep must confirm. A correction triggers another read-back. Three failed rounds means flag it.
4. The model never does arithmetic. Python does.
5. If the agent cannot stand behind a number, it writes no number.
6. It hangs up after 45 minutes on hold. It redials once after a dropped call.
7. Reps usually state the percent the plan pays. The agent converts to the patient's share in code and says both when reading back.
8. The model never sees the patient's name, date of birth or member ID.
9. The model's reading of coverage must match the payer's data. If it does not, no estimate is written.

## 11. Failure handling

| Situation | Agent behavior |
|---|---|
| Speech or model mishears a number | Read-back catches it, rep corrects, agent re-reads until confirmed |
| Hold longer than 45 minutes | Hangs up, flags "call back later" |
| Rep refuses to talk to an automated caller | Flags "call manually", checklist of all five questions |
| Phone menu dead end | Flags "call manually" |
| Call drops mid-way | Redials once, finishes if it recovers, else flags |
| Rep's answer unclear after a repeat | Flags |
| Payer API garbage or outage | Model chooses to phone; the call finishes the check |
| Payer has no API | Phones |
| Payer rejects the member | Flags "check member ID, DOB, payer"; the phone tool is blocked because a call would not fix it |
| Model and payer API data disagree | Case locks, no amount written, flag shows both values, checklist asks only the disputed field |
| Model tries to write a record without a matching reading | Refused by the guard |
| Model tries to phone after a rejected lookup, or before trying the API | Refused by the guard |
| Model call fails or the model never finishes | Flags the case |
| Coverage inactive or procedure non-covered | Flags as a genuine exception with the next step (new insurance, medical plan, self-pay) |
| Practice system blips | Retries and succeeds |
| Practice system down | Keeps the verified record, flags "enter manually" |

## 12. Existing products

Phone-calling and electronic verification tools already exist. We should say so, not claim novelty.
- [Prosper AI](https://www.getprosper.ai/who-we-serve/dental): voice agents that call insurers to verify dental benefits, for dental service organizations and outsourcers. Its page does not mention oral surgery.
- [Infinitus](https://www.infinitus.ai/): AI phone agents that talk to payers (UnitedHealthcare, Aetna and Optum are listed customers). Its page does not frame it as a dental or oral surgery benefit check.
- [Overjet](https://www.overjet.com/solutions/insurance-verification): dental verification through payer data feeds and portals (1,000+ payers), no phone calls.
- [Pearl](https://hellopearl.com/blog/9-ai-dental-insurance-verification-benefits-pearl-ai): electronic dental verification (300+ payers, four clearinghouses).

I found none that does medical-versus-dental routing for oral surgery, but that is from a few vendor pages, not proof.

**What we add:** one named oral surgery coordinator, the medical/dental routing, a read-back check on every number, a model that chooses tools while code blocks unsafe moves, and a checklist on every escalation. **Do not compare on telephony:** theirs is real, ours is simulated.

## 13. Hackathon requirements check

| Requirement | How it is met | Status |
|---|---|---|
| Name the person | Insurance and treatment coordinator, oral surgery practice, with her reported numbers | Done; confirm numbers |
| Tool we did not build, agent acts | Stedi eligibility API called by the model through `check_eligibility`; the agent also writes a record to the practice system and DynamoDB | Code done; **live Stedi run not done** |
| Tool use | Bedrock Converse tool loop chooses among five tools | Built, tested with a scripted planner and a misbehaving fake model; **live Bedrock run not done** |
| Show the failure path | Tool fails (Stedi AAA 42 live, saved timeout), tool returns garbage (saved HTML response), tool disagrees with the model (locked case), plus phone and write-back failures | Built; show on screen with captions |
| Two AWS services, one AI | Bedrock (AI) and DynamoDB, plus EventBridge Scheduler | Code for Bedrock and DynamoDB; **none run live yet**; EventBridge not deployed |
| Not a chatbot, not RAG | No chat interface, no document Q&A; it runs on a schedule and acts | Done |
| Human does not do the last step | Writes the record into the practice system; humans only get exceptions | Done (practice system is a mock) |
| Public repo, MIT, README that runs | LICENSE and README exist; runs offline with no keys | **Not pushed to GitHub yet** |
| 3-minute video, one-page writeup, roster | See section 16 and the writeup file | Not done |

## 14. Honest gaps

1. **No real telephony.** The insurer line in the demo is simulated (menu, hold, rep, drops, refusals). The call logic, extraction, read-back, hold limit and redial are real code with tests. A real phone adapter and speech layer are not built.
2. **Live Stedi, Bedrock and DynamoDB paths have never run.** Dental mock responses may differ from our fixtures (section 9, gap 4).
3. **Offline mode uses a scripted planner, not a model.** The guards are tested with a misbehaving fake model. Only a live run shows real Bedrock choosing sensible tools.
4. **Mock practice system.** It is ours. Stedi is the real third-party tool, so lead with it.
5. **Insurer portals are not automated.**
6. **Medical plans are not built.** Code today handles dental plans only. Medical needs a plan type on each case, the rule table, copay and out-of-pocket-maximum math, and medical questions on the phone script. Section 6 is the design and the rules are my best guess.
7. **The rule table has not been seen by a real oral surgery coordinator.** Sources disagree on impacted wisdom teeth in particular.
8. **Legal and policy questions for real calls:** recording-consent laws by state, whether insurers allow automated callers, and BAAs for PHI. The demo avoids them with synthetic data and a mock line. The writeup must say so.
9. **Her numbers are as reported** and should be confirmed.
10. **The demo data is failure-heavy on purpose** (8 of 14 flagged). Say so on screen.
11. **Two of the three required failures are injected, not natural.** Stedi test mode cannot return garbage or time out, and a real model rarely misreads a clean response. Both are staged with labelled switches. The AAA error mocks are real Stedi failures. Say this in the video and the writeup.

## 15. Build plan

**Developer tasks, in order**

| # | Task | Why |
|---|---|---|
| 1 | Create a Stedi account and a **test** API key. Copy the dental mock request bodies (Cigna, Cigna with procedure code, MetLife) and one AAA error mock (42 or 75). Create `appointments.live.json` using the exact mock values and service type `35`. Run each through `StediClient` and `validator.extract_authoritative`; fix any parsing mismatch | Satisfies "calls a tool we did not build". Biggest unknown |
| 2 | ~~Hybrid run mode~~ **Done**: `--live` now uses live Stedi and Bedrock with the simulated insurer line for phone cases. Fault-injection switches are also built (section 8). Check they behave with the real Stedi responses | Makes the full demo possible live |
| 3 | Enable a Claude model in Bedrock, create the DynamoDB table, set the env vars, run hybrid with `--trace`. Read the traces. If the model picks tools badly, tune `SYSTEM` in `planner.py` | Satisfies "two AWS services" and "tool use" |
| 4 | Deploy the weekly schedule (EventBridge Scheduler invoking the entry point on Lambda or ECS) | Makes "runs without her" true; third AWS service |
| 5 | Medical plan type, rule table, copay and out-of-pocket math, medical phone questions, fixtures and tests | Oral surgery realism. Optional if time is short |
| 6 | Spike a real phone adapter: one outbound call from AWS to a number we control, speech in and out | Answers "your phone is simulated". Go/no-go Wed noon |

**Calendar**

| When | Work |
|---|---|
| Mon Oct 5 (tonight) | Email hello@shravanthv.com for the credit code (lead only). Get the Stedi test key. Ask the coordinator for her top insurers, practice software, and medical vs dental share |
| Tue Oct 6 | Dev tasks 1 to 3. Fix gaps found. Push the repo to GitHub |
| Wed Oct 7 | Dev tasks 4 and 6. Go/no-go on live voice by noon: if go, connect it to the existing phone verifier; if no-go, ship the simulated line and say so |
| Thu Oct 8 | Dev task 5 if time. Polish the exception checklist. Record the transcript for the demo moment. Register for AWS Community Day |
| Fri Oct 9 | Freeze features. Test the README on a clean machine. Move the writeup into the Slack template. Roster ready |
| Sat Oct 10 | Record the 3-minute demo. Open the public repo logged out and check it |
| Sun Oct 11 | Submit well before 2:59 PM ET |

## 16. Demo plan (3 minutes)

**Goal:** a judge must see each of the three required things, labeled on screen: a named person, a tool we did not build, and the failure path (tool fails, tool returns garbage, tool disagrees with the model). **Pick the demo moment first: the read-back catching a wrong number.** Everything else supports it.

**Before recording:** run the hybrid mode (section 15, task 2) with `--trace`. Keep a fallback recording of the offline run in case a live service misbehaves. Put a small caption on screen for each scene, and a corner label where something is simulated.

| Time | Scene | On screen | What to say |
|---|---|---|---|
| 0:00 to 0:20 | The person | Writeup top. Large text: "Insurance and treatment coordinator, 3-surgeon oral surgery practice. 20+ calls a day. 15 minutes on hold. About 25 hours a week." | "This is her Monday. The agent does it instead." |
| 0:20 to 0:35 | How it works | The three-tier picture from section 4 (electronic, phone, her) | "It tries the cheapest way first. It only phones when it has to. She only sees what it can't stand behind." |
| 0:35 to 1:00 | Tier 1, live | Terminal run of the hybrid mode. Show one case's trace: `check_eligibility -> ok`, `submit_coverage -> accepted`, `write_record -> verified and written`. Then the record in the practice system | "Stedi, which we did not build, answers. Bedrock chooses the tools. Code checks the reading and does the math." Caption: "Stedi (live)" and "Bedrock chooses tools (live)" |
| 1:00 to 1:30 | The demo moment: phone | Omar Khan's transcript (A11). Highlight "annual maximum remaining $150" then the rep's "no, fifteen hundred" then "$1,500" confirmed and the call reference | "Insurer has no electronic line, so it phones. It mishears fifteen hundred as one fifty. It reads it back. The rep corrects it. A wrong number never reaches the estimate." Corner label: "Insurer line simulated" |
| 1:30 to 2:30 | Failure path, three captions | See below | "Now what happens when things go wrong." |
| 2:30 to 3:00 | The result | Summary lines: records written, flagged, hold time absorbed. Then the exception list with checklists. Last card: what is simulated, what is next | "Zero retyping for the clean cases. The rest come with the exact questions to ask. Not covered yet: portals, medical plans, real phone lines." |

**Requirement 3 map: the brief's three failures, where they appear, and whether they are real**

| The brief says | Scene | How it is produced | Real or injected | What the agent does |
|---|---|---|---|---|
| The tool fails | 1:30, Stedi returns AAA 42 (payer unable to respond) | Stedi's own error mock, live | **Real Stedi error** | Model chooses to phone; hold passes 45 minutes; case lands on the exception list with a checklist |
| The tool fails | 1:30, no response at all | `--stedi-fault A5=timeout` in the real client (use if the AAA 42 mock is awkward) | Injected, labelled | Same as above |
| The tool returns garbage | 1:45 | `--stedi-fault A4=garbage`: real request sent, HTML page returned in place of the response | Injected, labelled | Model chooses to phone; verified record written; nothing guessed |
| The tool disagrees with the model | 2:00 | `--inject-wrong-reading A6:annual_max_remaining=1500` against live Bedrock: payer field says $400, "model" says $1,500 | Injected, labelled | Case locks, no number written, flag shows both values, checklist asks one question |

Say in the video: "Stedi's test mode can't produce garbage, so we inject it. A real model rarely misreads a clean response, so we force one to show the guard." Judges check that failure handling exists and is shown; saying plainly what is staged protects the responsible-AI score.

**Failure path scenes (1:30 to 2:30), about 15 seconds each, in this order**
1. **TOOL FAILS.** Stedi returns an AAA error (42, payer unable to respond; use the live error mock) or the saved timeout case (Ana Silva, A5). The trace shows `check_eligibility -> transient`, then `phone_insurer`; the hold passes 45 minutes and the agent hangs up. The case lands on the exception list: "Payer API did not respond. Phone check failed: Hold exceeded 45 minutes."
2. **TOOL RETURNS GARBAGE.** The payer response is an HTML page (Tom Baker, A4). The trace shows `check_eligibility -> garbage`, then `phone_insurer -> ok`, then a verified record. Say: "It did not crash and it did not guess."
3. **TOOL DISAGREES WITH THE MODEL.** Dee Okafor (A6): the model reads $1,500 annual maximum; the payer's raw field says $400. The trace shows `submit_coverage -> REJECTED annual_max_remaining: payer=400.0 model=1500.0`, then `escalate`. No number is written. The checklist asks only about the annual maximum. Say: "The model never has the last word."
4. **Time permitting (one line each):** a guard blocks an unsafe move (run the test where a fake model tries to write without a matching reading and is refused); the practice system returns a 503 and the record is flagged "enter manually" (Sam Reyes, A8); a rep refuses an automated caller (Hana Seo, A12).

**Real vs simulated, to say out loud or caption**

| Piece | Real or simulated |
|---|---|
| Stedi eligibility | Real API, test mode with Stedi's mock patients |
| Bedrock choosing tools | Real in live mode |
| DynamoDB | Real in live mode |
| Insurer phone line | Simulated (call logic is real code) |
| Garbage and timeout responses | Injected from saved files |
| Practice management system | Mock |
| Patients | Synthetic |

**Demo data note (say it on screen):** the 14 cases are built to show every failure path, so 8 are flagged. Real weeks would be mostly clean cases.

**Offline numbers for reference** (from `python -m coverage_agent`): 14 cases, 6 verified, 8 flagged, 7 phone calls, 124 minutes of hold absorbed. The live hybrid numbers will differ.

## 17. Demo tips

**What to say so the audience understands what they are seeing**
1. **Explain the failure-heavy data on screen.** "These 14 cases are built to trigger every failure path, so 8 are flagged. A real week would be mostly clean cases." Without this, a judge can read 6 of 14 as "works 43% of the time." Option: run a short clean batch first (all verified), then the stress batch.
2. **Label what is real and what is simulated, as captions in the corner of the screen** (full table in section 16): Stedi live, Bedrock live, DynamoDB live, insurer phone line simulated, practice system a mock, patients synthetic. Say the simulated parts early and plainly. Judges respect it and punish discovering it.
3. **Say which failures are injected.** Garbage, timeout and the wrong reading are staged because Stedi's test mode cannot produce them and a real model rarely misreads a clean response. The Stedi AAA 42 error is real.
4. **Start with the person and the cost,** in her numbers (20+ calls, 15 minutes on hold, about 25 hours a week), and say they are as she reported them.
5. **Show the tool trace once.** The lines `check_eligibility`, `submit_coverage`, `write_record` are the proof that a model chose the tools. Do not scroll the full 14-case trace.
6. **Show the exception checklist,** not just the flag. It shows the handoff to her is useful, not just an error.
7. **Do not compare on telephony.** Competitors' calls are real and ours are simulated. Compare on the checks around the call: read-back, routing, guards, checklist.
8. **Close with what is not covered yet:** insurer portals, medical plans, a real phone line. One sentence.

**Staging and recording**
- Pick the demo moment first (the read-back catching a wrong number) and build the cut backward from it. Keep it in the middle, not the end, so a short cut still contains it.
- Dry-run once with a timer. Three minutes is a hard cap. Cut scenes, not narration speed.
- Large terminal font. Short commands. Pre-type or paste commands so there is no typing on screen.
- Run everything once before recording. Keep an offline recording as a fallback in case a live service misbehaves. Record in short segments and edit together.
- Never show the Stedi key, AWS credentials or account pages. Clear environment variable output from the terminal.
- Synthetic data only. No real patient names in the video, the repo or the writeup.
- Upload as YouTube unlisted or Loom, then open the link logged out in a private window before submitting.
- Open the GitHub repo logged out the same way. A 404 does not count.

**If you reach the live round on Oct 13 (5 minutes, hard stop)**
- Same order, a bit more time on the guards: show the test where a misbehaving model tries to write without a matching reading and is refused.
- Have the offline run ready to switch to if Wi-Fi or a live service fails.
- Expect questions on the simulated phone line, the legal side of AI calls, and how this differs from Prosper and Infinitus. Section 12 and gap 8 have the answers.
- Register for AWS Community Day beforehand. You cannot be called on stage without it.

## 18. Risks

- **Voice is the riskiest build.** Mitigation: go/no-go Wednesday noon, simulated line as the fallback, and say so in the video.
- **Live Stedi or Bedrock surprises** (response shapes, model picking odd tools). Mitigation: start with dev tasks 1 to 3 on Tuesday; keep the offline recording as a fallback.
- **Insurer or legal limits on automated callers.** Mitigation: disclosure on every call, synthetic data only, flagged clearly in the writeup.
- **Judges may see the simulated line and mock practice system as ours.** Mitigation: say so up front, lead with Stedi as the real tool, and add a real telephony call if the spike works.
- **Competitors already exist** (section 12). Mitigation: acknowledge them in the writeup, compare on checks and routing, not telephony.

## 19. Sources

- [AMA 2024 market share report](https://www.ama-assn.org/press-center/ama-press-releases/ama-report-health-insurance-giants-tighten-grip-us-markets)
- [Delta Dental about page](https://www.deltadental.com/us/en/about-us.html)
- [Largest dental carriers, 2017 ranking](https://www.drbicuspid.com/home/article/15373515/top-5-large-group-dental-carriers-in-the-us)
- [Oral surgeon's billing guide (medical vs dental)](https://maxillosoft.com/oral-surgery-medical-billing-guide/)
- [Oral surgery practice insurance page](https://omsofutah.com/patient-information/insurance/)
- [Oral surgery practice medical vs dental page](https://www.hermitageos.com/patient-information/insurance-payment-options/medical-vs-dental-insurance/)
- [Oral surgery software guide (DSN, a vendor)](https://www.dsn.com/whats-the-best-oral-surgery-software-in-2026/)
- [Oral surgery software guide (MaxilloSoft, a vendor)](https://maxillosoft.com/oral-surgery-software-for-surgeons/)
- [OMSVision](https://www.omsvision.com/about/aboutoms)
- [Stedi eligibility API reference](https://www.stedi.com/docs/healthcare/api-reference/post-healthcare-eligibility)
- [Stedi eligibility mock requests](https://www.stedi.com/docs/healthcare/api-reference/mock-requests-eligibility-checks)
- [Stedi redesigned eligibility API](https://www.stedi.com/blog/introducing-our-redesigned-json-real-time-eligibility-check-api)
- [Stedi test API keys](https://www.stedi.com/changelog/introducing-test-api-keys-for-select-apis)
- [Prosper AI for dental practices](https://www.getprosper.ai/who-we-serve/dental)
- [Infinitus](https://www.infinitus.ai/)
- [Overjet insurance verification](https://www.overjet.com/solutions/insurance-verification)
- [Pearl, AI dental insurance verification](https://hellopearl.com/blog/9-ai-dental-insurance-verification-benefits-pearl-ai)
