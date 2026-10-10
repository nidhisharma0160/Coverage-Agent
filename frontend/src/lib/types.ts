// Mirrors backend/src/coverage_agent/models.py's CaseRecord and its nested
// types exactly (field names/shape). This is a read-only dashboard — these
// types describe what the FastAPI read API returns, never something the
// frontend constructs or sends back.

export type CaseStatus = "verified" | "flagged" | "in_progress";
export type DataSourceType = "synthetic_demo" | "real_source";
export type PlanType = "dental" | "medical";

export interface ToolCallRecord {
  tool: string;
  turn: number;
  outcome_summary: string;
  timestamp: string;
}

export interface AuthoritativeBenefit {
  active: boolean | null;
  covered: boolean | null;
  coinsurance_percent: string | null;
  deductible_remaining: string | null;
  annual_max_remaining: string | null;
  copay: string | null;
  out_of_pocket_max_remaining: string | null;
  verified_allowed_amount: string | null;
  source: string;
}

export interface PatientPortion {
  plan_type: PlanType;
  amount: string;
  is_synthetic_estimate: boolean;
  basis: string;
  allowed_amount: string | null;
  deductible_applied: string | null;
  patient_coinsurance_share: string | null;
}

export interface FieldMismatch {
  field: string;
  payer_value: string | boolean | null;
  model_value: string | boolean | null;
}

export interface EscalationReason {
  code: string;
  message: string;
  checklist: string[];
  disputed_fields: string[];
  mismatches: FieldMismatch[];
}

export interface CaseRecord {
  appt_id: string;
  status: CaseStatus;
  data_source: DataSourceType | null;
  plan_type: PlanType | null;
  payer_id: string | null;
  procedure_codes: string[] | null;
  verified_benefit: AuthoritativeBenefit | null;
  patient_portion: PatientPortion | null;
  escalation: EscalationReason | null;
  trace: ToolCallRecord[];
  call_reference_number: string | null;
  transcript: string[] | null;
  updated_at: string | null;
  pm_write_back_completed: boolean;
  planner_source: string | null;
}
