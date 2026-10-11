# Coverage Agent

**An AI agent that checks a patient's dental insurance before surgery, so the practice's coordinator doesn't have to spend hours on hold.**

Live demo: **https://main.d267yjufjz1jg9.amplifyapp.com**

---

## How this meets the challenge

| AWS Community Day "Hand it off" requirement | Coverage Agent |
|---|---|
| **Name the person** | The one insurance coordinator at a small oral surgery practice, who spends close to 25 hours a week on hold |
| **Call a tool you didn't build** | Stedi's electronic eligibility API, and Amazon Bedrock tool use for every decision |
| **Show the failure path** | Two of the three demo cases are failures: an insurer that refuses the call, and a reading that doesn't match the insurer, which locks the case |
| **Not a human doing the last step** | The agent writes the finished record itself. People only see the cases it can't resolve. |
| **2+ AWS services, one of them AI** | Amazon Bedrock and Amazon Polly (AI), plus Lambda, API Gateway, DynamoDB and Amplify |
| **No real patient data** | All case data is synthetic |

## The problem

At a small oral surgery practice, one coordinator checks insurance coverage for every upcoming surgery (extractions, wisdom teeth, bone grafts, implants). Most insurers offer an electronic check, but the answer often leaves out details a surgery depends on (like how much of the annual maximum is left), so the check usually ends in a phone call:

- About **75%** of checks need a phone call
- About **15 minutes** on hold per call
- **20+** calls a day
- Close to **25 hours a week** spent on hold

The numbers that come back (deductible left, coinsurance, annual maximum) set the patient's estimate and deposit, so they have to be right.

## What Coverage Agent does

For each upcoming case, the agent works through the same steps the coordinator would:

1. **Checks coverage online first.** It asks the insurer's electronic eligibility system through [Stedi](https://www.stedi.com/). This is fast and cheap.
2. **Calls the insurer if it has to.** If the online answer is missing details, the agent places a call, asks for each benefit and reads every number back to the rep to catch mistakes.
3. **Double-checks every number.** Plain code, not the AI, compares each value the agent reports against what the insurer actually said. One mismatch locks the case.
4. **Writes the result.** If everything matches, it calculates the patient's estimate (again in plain code) and saves a finished record.
5. **Hands off what it can't resolve.** If the insurer refuses, the data conflicts, or anything is unclear, the agent stops and gives the coordinator a plain-language reason and a checklist. It never guesses.

The coordinator only has to look at the cases that genuinely need a person.

### The ladder: cheapest channel first

Insurers can be checked three ways, from cheapest to most expensive: an electronic eligibility check, the insurer's website portal, or a phone call with a rep. Coverage Agent climbs down that ladder only as far as it has to, and the coordinator sees only what's left at the bottom.

```mermaid
flowchart TD
    A["All upcoming cases"] --> B["1. Electronic check (Stedi)<br/>No call needed when the answer is complete"]
    B -->|answer incomplete| C["2. Insurer portal<br/>Not automated yet (next)"]
    C -.-> D
    B -->|answer incomplete| D["3. Phone call with the insurer<br/>Agent asks and reads every number back (simulated)"]
    D -->|refused, unclear or mismatched| E["4. Coordinator<br/>Only the exceptions, each with a checklist"]
    B -->|all details confirmed| F["Verified record + patient estimate"]
    D -->|all details confirmed| F

    style C stroke-dasharray: 5 5
```

At this practice, about 75% of checks end in a phone call today, because electronic answers often leave out what a surgery depends on. That's the step that takes the coordinator's time, and it's the step the agent takes over.

### How the agent decides

Each turn, an AI model on **Amazon Bedrock** looks at the case so far and picks one of five tools:

| Tool | What it does |
|---|---|
| `check_eligibility` | Asks the insurer's electronic system (Stedi) |
| `phone_insurer` | Calls the insurer (simulated) and confirms each number by reading it back |
| `submit_coverage` | Reports the benefits it found, to be checked by code |
| `write_record` | Saves the finished, verified record with the estimate |
| `escalate` | Stops and hands the case to the coordinator with a checklist |

Plain code enforces the order: no phone call before the electronic check, at most one call per case, and no record written until every number has passed the check. The agent remembers everything that has happened on the case so far, and it has to finish within 8 turns or the case is escalated.

```mermaid
flowchart LR
    A[Upcoming case] --> B{AI picks next step<br/>Amazon Bedrock}
    B --> C[Electronic check<br/>Stedi API]
    B --> D[Call the insurer<br/>simulated]
    C --> B
    D --> B
    B --> E[Check every number<br/>plain code]
    E -->|all match| F[Write record + estimate]
    E -->|mismatch| G[Hand off to coordinator]
    B -->|unclear or refused| G
    F --> H[(Case records<br/>DynamoDB)]
    G --> H
    H --> I[Website<br/>dashboard + demo]
```

## How we keep it safe

The rule of the project: **the AI decides what to do next, never what's true.**

- The AI **never does the math**. Patient estimates are calculated in ordinary, tested code.
- The AI **never invents a number**. Every value it reports is checked against the insurer's own answer before it's used.
- The AI **never sees who the patient is**. It only gets an appointment ID, the insurer, the procedure and the date. Names, birthdays and member IDs stay with the tools.
- **Anything uncertain goes to a person.** Unknown, missing or conflicting information is always escalated, never filled in.
- **Every number cites its source.** Each verified value records where it came from: the insurer's electronic response, or the rep's confirmed read-back on the call (with the call's reference number).
- **Everything is logged**, so every decision can be reviewed step by step.

## Try it

**On the web:** open the [live demo](https://main.d267yjufjz1jg9.amplifyapp.com).

- **Agent Demo** replays three recorded cases step by step, including the insurer phone call (with audio):
  - **Successful verification:** benefits confirmed on the call, estimate written.
  - **Insurer refusal:** the rep won't talk to an automated caller, so the case goes to the coordinator.
  - **Conflicting benefits:** the reported number doesn't match the insurer's, so the case is locked.

  Two of the three cases were picked on purpose to show how the agent handles failures. They don't reflect how often checks fail.
- **Dashboard** shows the case list and the full record for each case.

**Live run with the real AI:** `backend/scripts/live_bedrock_demo.py` runs a case end to end with Amazon Bedrock making the decisions and a real Stedi test-mode request, narrating each step as it happens. It uses real, billed AWS calls, so it's run deliberately (see the script for the required settings).

## What's real and what's simulated

This is a hackathon prototype, and we want to be clear about what's real.

| Part | Status |
|---|---|
| Agent loop, safety checks, estimate math | Real code, with tests |
| AI decision-making (Amazon Bedrock) | Real; the live script uses it. The website's three demo cases are replays of recorded runs. |
| Electronic eligibility (Stedi) | Real API, in test mode |
| Insurer phone calls | **Simulated.** No real insurer is ever called. The call voices are generated with Amazon Polly. |
| Insurers shown in the demo | Fictional. No affiliation with any carrier. |
| Patients and case data | Synthetic only. No real patient data anywhere. |
| Practice-management system | A mock, built for this project |
| Insurer website portals | Not automated yet |

## What we'd build next

- **Insurer portal checks**, the middle step of the ladder: logging into insurers' websites when the electronic answer is incomplete, before falling back to a call
- **A weekly automatic run on AWS**, checking every upcoming case without anyone starting it
- **Real phone calls** through Amazon Connect, where insurers allow automated callers
- **Medical insurance**, for procedures like infected or impacted wisdom teeth that are often billed to medical plans first, including anesthesia coverage
- **A direct connection** to the practice's real scheduling and billing software

## Built with

- **Amazon Bedrock** for the agent's decisions (Claude Haiku 4.5)
- **Amazon Polly** for the demo call audio
- **AWS Lambda + API Gateway** for the read-only API
- **Amazon DynamoDB** for case records
- **AWS Amplify** for hosting the website
- **Stedi** for electronic insurance eligibility checks
- **Python 3.12 + FastAPI** for the backend, **Next.js + TypeScript** for the website

## Run it on your computer

No AWS account or API keys are needed. By default everything runs locally with sample data.

**1. Backend** (needs Python 3.12)

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
python scripts/seed_demo_cases.py      # creates the three demo cases
uvicorn coverage_agent.api.main:app --reload --port 8000
```

**2. Website** (needs Node.js 22 or newer), in a second terminal

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Then open **http://localhost:3000**.

**Run the tests** (500+ backend tests, including the safety rules, and 140+ website tests)

```bash
(cd backend && pytest)              # backend, with its venv active
(cd frontend && npm run test)       # website
```

## Want the details?

- [Technical overview](docs/TECHNICAL_OVERVIEW.md): architecture, every tool the agent can use, and the full setup and configuration guide
- [Product spec](docs/coverageagentSPEC.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [implementation plan](docs/IMPLEMENTATION_PLAN.md) and [risks](docs/RISKS.md)
- [CLAUDE.md](CLAUDE.md): the project's non-negotiable safety rules and coding standards

## License

[MIT](LICENSE)
