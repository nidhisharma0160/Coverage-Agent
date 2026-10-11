import type { FieldMismatch } from "@/lib/types";
import { fieldShortLabel } from "@/lib/fieldLabels";

function formatValue(value: string | boolean | null): string {
  if (value === null) return "Not provided";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return value;
}

// Only ever rendered with escalation.mismatches already on the persisted
// record — every value shown here comes straight from
// FieldMismatch.payer_value/model_value (structured, Decimal-or-bool-or-
// null fields set by agent.py from validator.compare_reading's own
// result). Nothing here is parsed from free text or invented.
export function MismatchPanel({ mismatches }: { mismatches: FieldMismatch[] }) {
  if (mismatches.length === 0) {
    return null;
  }

  return (
    <div className="card">
      <h2 className="cardTitle">Mismatch detected: human review required</h2>
      <div className="tableWrapper" role="region" aria-label="Mismatched fields" tabIndex={0}>
        <table className="caseTable">
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Insurer-reported value</th>
              <th scope="col">Submitted model value</th>
            </tr>
          </thead>
          <tbody>
            {mismatches.map((m) => (
              <tr key={m.field}>
                <td>{fieldShortLabel(m.field)}</td>
                <td>{formatValue(m.payer_value)}</td>
                <td>{formatValue(m.model_value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
