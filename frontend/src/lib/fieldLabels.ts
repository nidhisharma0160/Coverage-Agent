// Mirrors backend/src/coverage_agent/followup.py's _FIELD_LABELS exactly,
// so a disputed/missing field name reads the same way here as in the
// agent's own checklist text.
const FIELD_LABELS: Record<string, string> = {
  active: "whether the plan is active",
  covered: "whether this procedure is covered",
  coinsurance_percent: "the coinsurance / plan-paid percentage",
  deductible_remaining: "the remaining deductible",
  annual_max_remaining: "the remaining annual maximum",
  copay: "the copay",
  out_of_pocket_max_remaining: "the remaining out-of-pocket maximum",
};

// A shorter, title-cased form for compact table/row headers (vs. the
// sentence-style labels above, used in prose).
const FIELD_SHORT_LABELS: Record<string, string> = {
  active: "Active",
  covered: "Covered",
  coinsurance_percent: "Coinsurance percent",
  deductible_remaining: "Deductible remaining",
  annual_max_remaining: "Annual max remaining",
  copay: "Copay",
  out_of_pocket_max_remaining: "Out-of-pocket max remaining",
};

export function fieldLabel(field: string): string {
  return FIELD_LABELS[field] ?? field;
}

export function fieldShortLabel(field: string): string {
  return (
    FIELD_SHORT_LABELS[field] ??
    field
      .split("_")
      .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
      .join(" ")
  );
}
