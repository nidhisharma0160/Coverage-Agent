import type { CaseRecord } from "./types";

export function makeVerifiedCase(overrides: Partial<CaseRecord> = {}): CaseRecord {
  return {
    appt_id: "DEMO-A-SUCCESS",
    status: "verified",
    data_source: "synthetic_demo",
    plan_type: "dental",
    payer_id: "TENVORA_INSURANCE_INCOMPLETE",
    procedure_codes: ["D7140"],
    verified_benefit: {
      active: true,
      covered: true,
      coinsurance_percent: "0.8",
      deductible_remaining: "50.00",
      annual_max_remaining: "1000.00",
      copay: null,
      out_of_pocket_max_remaining: null,
      verified_allowed_amount: null,
      source: "phone_readback",
    },
    patient_portion: {
      plan_type: "dental",
      amount: "80.00",
      is_synthetic_estimate: true,
      basis: "(SYNTHETIC DEMO ESTIMATE — billed fee treated as allowed amount)",
      allowed_amount: "200.0",
      deductible_applied: "50.00",
      patient_coinsurance_share: "30.000",
    },
    escalation: null,
    trace: [
      {
        tool: "check_eligibility",
        turn: 1,
        outcome_summary: "check_eligibility -> ok",
        timestamp: "2026-10-09T00:00:00Z",
      },
      {
        tool: "phone_insurer",
        turn: 2,
        outcome_summary: "phone_insurer -> ok",
        timestamp: "2026-10-09T00:00:01Z",
      },
      {
        tool: "submit_coverage",
        turn: 3,
        outcome_summary: "submit_coverage -> accepted",
        timestamp: "2026-10-09T00:00:02Z",
      },
      {
        tool: "write_record",
        turn: 4,
        outcome_summary: "write_record -> verified and written",
        timestamp: "2026-10-09T00:00:03Z",
      },
    ],
    call_reference_number: "REF-TENVORA-0001",
    transcript: ["AGENT: Hello, this is an automated assistant."],
    updated_at: "2026-10-09T00:00:03Z",
    pm_write_back_completed: true,
    planner_source: "offline_scripted",
    ...overrides,
  };
}

export function makeFlaggedCase(overrides: Partial<CaseRecord> = {}): CaseRecord {
  return {
    appt_id: "DEMO-B-REFUSAL",
    status: "flagged",
    data_source: "synthetic_demo",
    plan_type: "dental",
    payer_id: "BREVANTA_INSURANCE_UNSUPPORTED",
    procedure_codes: ["D7140"],
    verified_benefit: null,
    patient_portion: null,
    escalation: {
      code: "rep_refused",
      message:
        "The representative would not continue with an automated caller. Call manually.",
      checklist: [
        "Is the plan active for this patient?",
        "Is the procedure covered under this plan?",
      ],
      disputed_fields: [],
      mismatches: [],
    },
    trace: [
      {
        tool: "check_eligibility",
        turn: 1,
        outcome_summary: "check_eligibility -> unsupported",
        timestamp: "2026-10-09T00:00:00Z",
      },
      {
        tool: "phone_insurer",
        turn: 2,
        outcome_summary: "phone_insurer -> failed",
        timestamp: "2026-10-09T00:00:01Z",
      },
      {
        tool: "escalate",
        turn: 3,
        outcome_summary: "escalate -> rep_refused",
        timestamp: "2026-10-09T00:00:02Z",
      },
    ],
    call_reference_number: null,
    transcript: [
      "SYSTEM: Dialing BREVANTA_INSURANCE_UNSUPPORTED to verify benefits for appointment DEMO-B-REFUSAL.",
      "SYSTEM: On hold for 5 minutes.",
      "AGENT: Hello, this is an automated assistant calling to verify benefits. This call may be recorded for quality and accuracy.",
      "REPRESENTATIVE: I'm not comfortable speaking with an automated system. Please have someone call back.",
    ],
    updated_at: "2026-10-09T00:00:02Z",
    pm_write_back_completed: false,
    planner_source: "offline_scripted",
    ...overrides,
  };
}

export function makeConflictCase(overrides: Partial<CaseRecord> = {}): CaseRecord {
  return makeFlaggedCase({
    appt_id: "DEMO-C-CONFLICT",
    payer_id: "TENVORA_INSURANCE_INCOMPLETE",
    trace: [
      {
        tool: "check_eligibility",
        turn: 1,
        outcome_summary: "check_eligibility -> ok",
        timestamp: "2026-10-09T00:00:00Z",
      },
      {
        tool: "phone_insurer",
        turn: 2,
        outcome_summary: "phone_insurer -> ok",
        timestamp: "2026-10-09T00:00:01Z",
      },
      {
        tool: "submit_coverage",
        turn: 3,
        outcome_summary:
          "submit_coverage -> REJECTED annual_max_remaining: payer=1000.00 model=1500.0",
        timestamp: "2026-10-09T00:00:02Z",
      },
      {
        tool: "escalate",
        turn: 4,
        outcome_summary: "escalate -> field_mismatch",
        timestamp: "2026-10-09T00:00:03Z",
      },
    ],
    call_reference_number: "REF-TENVORA-0001",
    transcript: ["AGENT: Hello, this is an automated assistant."],
    updated_at: "2026-10-09T00:00:03Z",
    escalation: {
      code: "field_mismatch",
      message:
        "The model's reading of coverage did not match the payer's data. No estimate was written.",
      checklist: ["Confirm the remaining annual maximum directly with the payer."],
      disputed_fields: ["annual_max_remaining"],
      mismatches: [
        {
          field: "annual_max_remaining",
          payer_value: "1000.00",
          model_value: "1500.0",
        },
      ],
    },
    ...overrides,
  });
}
