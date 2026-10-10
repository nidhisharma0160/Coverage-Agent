import type { PatientPortion } from "@/lib/types";
import { formatMoney } from "@/lib/format";

// Only ever rendered when patient_portion is non-null (the caller checks).
// is_synthetic_estimate is always surfaced as a visible, explicit label —
// never inferred or hidden — per the "never display a fabricated verified
// outcome" requirement. Every row below is a field calculator.py already
// computed and persisted — nothing here is derived or parsed by the
// frontend.
export function EstimatePanel({ portion }: { portion: PatientPortion }) {
  return (
    <div className="card">
      <h2 className="cardTitle">Patient estimate</h2>
      <div className="estimateCallout">
        {portion.is_synthetic_estimate && (
          <span
            className="badge badgeSynthetic"
            style={{ marginBottom: "0.5rem" }}
          >
            SYNTHETIC DEMO ESTIMATE
          </span>
        )}

        <dl className="estimateRows">
          <div className="estimateRow">
            <dt>Allowed amount</dt>
            <dd>
              {formatMoney(portion.allowed_amount)}
              {portion.is_synthetic_estimate && (
                <span className="estimateCaveat">
                  {" "}
                  — synthetic assumption (billed fee treated as the
                  allowed amount), not a verified contracted rate
                </span>
              )}
            </dd>
          </div>
          <div className="estimateRow">
            <dt>Deductible applied</dt>
            <dd>{formatMoney(portion.deductible_applied)}</dd>
          </div>
          <div className="estimateRow">
            <dt>Patient coinsurance share</dt>
            <dd>{formatMoney(portion.patient_coinsurance_share)}</dd>
          </div>
          <div className="estimateRow estimateRowTotal">
            <dt>Total patient estimate</dt>
            <dd className="estimateAmount">{`$${portion.amount}`}</dd>
          </div>
        </dl>

        <div className="estimateBasis">{portion.basis}</div>
      </div>
    </div>
  );
}
