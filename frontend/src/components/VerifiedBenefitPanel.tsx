import type { AuthoritativeBenefit } from "@/lib/types";

function Field({
  label,
  value,
}: {
  label: string;
  value: string | boolean | null;
}) {
  const display =
    value === null || value === undefined
      ? "Unknown"
      : typeof value === "boolean"
        ? value
          ? "Yes"
          : "No"
        : value;
  return (
    <div>
      <div className="fieldLabel">{label}</div>
      <div className={value === null ? "fieldValueUnknown" : "fieldValue"}>
        {display}
      </div>
    </div>
  );
}

const SOURCE_LABELS: Record<string, string> = {
  stedi_271: "Electronic eligibility (Stedi 271)",
  phone_readback: "Simulated insurer phone read-back",
};

export function VerifiedBenefitPanel({
  benefit,
}: {
  benefit: AuthoritativeBenefit;
}) {
  return (
    <div className="card">
      <h2 className="cardTitle">Verified benefit fields</h2>
      <p className="fieldLabel" style={{ marginBottom: "0.75rem" }}>
        Source: {SOURCE_LABELS[benefit.source] ?? benefit.source}
      </p>
      <div className="fieldGrid">
        <Field label="Active" value={benefit.active} />
        <Field label="Covered" value={benefit.covered} />
        <Field
          label="Coinsurance (plan pays)"
          value={
            benefit.coinsurance_percent != null
              ? `${Number(benefit.coinsurance_percent) * 100}%`
              : null
          }
        />
        <Field
          label="Deductible remaining"
          value={
            benefit.deductible_remaining != null
              ? `$${benefit.deductible_remaining}`
              : null
          }
        />
        <Field
          label="Annual max remaining"
          value={
            benefit.annual_max_remaining != null
              ? `$${benefit.annual_max_remaining}`
              : null
          }
        />
        <Field
          label="Copay"
          value={benefit.copay != null ? `$${benefit.copay}` : null}
        />
      </div>
    </div>
  );
}
