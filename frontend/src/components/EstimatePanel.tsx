"use client";

import { useRef } from "react";
import type { PatientPortion } from "@/lib/types";
import { formatMoney, formatTimestamp } from "@/lib/format";
import { insurerIdentityForPayerId } from "@/lib/insurers";
import { LogoMark } from "./Logo";
import { InsurerLogo } from "./InsurerLogo";

// Only ever rendered when patient_portion is non-null (the caller checks).
// is_synthetic_estimate is always surfaced as a visible, explicit label —
// never inferred or hidden — per the "never display a fabricated verified
// outcome" requirement. Every amount below is a field calculator.py already
// computed and persisted — nothing here is derived or parsed by the
// frontend.
//
// Laid out as a printable estimate document; "Save as PDF" prints just
// this sheet (see the .printingEstimate rules in globals.css).

// The practice name is the synthetic default from backend/.env.example's
// CLINIC_NAME, never a real practice.
const PRACTICE_NAME = "Synthetic Oral Surgery Group";

export function EstimatePanel({
  portion,
  apptId,
  payerId,
  procedureCodes,
  issuedAt,
}: {
  portion: PatientPortion;
  apptId?: string;
  payerId?: string | null;
  procedureCodes?: string[] | null;
  issuedAt?: string | null;
}) {
  const docRef = useRef<HTMLElement>(null);

  // Print a copy of just this sheet: everything else on the page is hidden
  // (display: none, so it can't add blank pages), and the browser's print
  // dialog offers "Save as PDF".
  function handleSavePdf() {
    if (!docRef.current) return;
    const sheet = document.createElement("div");
    sheet.className = "printSheet";
    sheet.appendChild(docRef.current.cloneNode(true));
    document.body.appendChild(sheet);
    document.body.classList.add("printingEstimate");
    const done = () => {
      document.body.classList.remove("printingEstimate");
      sheet.remove();
      window.removeEventListener("afterprint", done);
    };
    window.addEventListener("afterprint", done);
    window.print();
  }

  const insurer = payerId ? insurerIdentityForPayerId(payerId) : null;

  return (
    <section className="estimateWrap" aria-labelledby="estimate-title">
      <div className="estimateActions">
        <h2 id="estimate-title" className="cardTitle estimateHeading">
          Patient estimate
        </h2>
        <button type="button" className="btn btnSecondary" onClick={handleSavePdf}>
          <svg className="btnIconSvg" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 19h14" />
          </svg>
          Save as PDF
        </button>
      </div>

      <article className="estimateDoc" ref={docRef}>
        <header className="estimateDocHead">
          <div className="estimateDocBrand">
            <LogoMark className="estimateDocLogo" />
            <div>
              <p className="estimateDocPractice">{PRACTICE_NAME}</p>
              <p className="estimateDocVia">
                Prepared with <span className="estimateDocVend">Coverage</span>{" "}
                <em>Agent</em>
              </p>
            </div>
          </div>
          <div className="estimateDocMeta">
            <p className="estimateDocTitle">Estimate</p>
            {apptId && <p className="estimateDocNumber">No. EST-{apptId}</p>}
            {issuedAt && <p className="estimateDocDate">{formatTimestamp(issuedAt)}</p>}
          </div>
        </header>

        {portion.is_synthetic_estimate && (
          <p className="estimateStamp">
            <span className="badge badgeSynthetic">SYNTHETIC DEMO ESTIMATE</span>
            <span className="estimateStampNote">Not a real patient or a real bill.</span>
          </p>
        )}

        <dl className="estimateDocDetails">
          {apptId && (
            <div>
              <dt>Appointment</dt>
              <dd className="estimateMono">{apptId}</dd>
            </div>
          )}
          {procedureCodes && procedureCodes.length > 0 && (
            <div>
              <dt>Procedure</dt>
              <dd className="estimateMono">{procedureCodes.join(", ")}</dd>
            </div>
          )}
          {insurer && (
            <div>
              <dt>Insurance</dt>
              <dd className="estimateInsurer">
                <InsurerLogo insurer={insurer} className="estimateInsurerLogo" />
                {insurer.name} (simulated)
              </dd>
            </div>
          )}
          <div>
            <dt>Plan type</dt>
            <dd className="estimateCap">{portion.plan_type}</dd>
          </div>
        </dl>

        <table className="estimateTable">
          <caption className="visuallyHidden">Estimate line items</caption>
          <thead>
            <tr>
              <th scope="col">Description</th>
              <th scope="col" className="estimateNum">
                Amount
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">
                Allowed amount
                {portion.is_synthetic_estimate && (
                  <span className="estimateCaveat">
                    Synthetic assumption (billed fee treated as the allowed
                    amount), not a verified contracted rate
                  </span>
                )}
              </th>
              <td className="estimateNum">{formatMoney(portion.allowed_amount)}</td>
            </tr>
            <tr>
              <th scope="row">Deductible applied</th>
              <td className="estimateNum">{formatMoney(portion.deductible_applied)}</td>
            </tr>
            <tr>
              <th scope="row">Patient coinsurance share</th>
              <td className="estimateNum">
                {formatMoney(portion.patient_coinsurance_share)}
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr className="estimateTotalRow">
              <th scope="row">Total patient estimate</th>
              <td className="estimateNum estimateAmount">{`$${portion.amount}`}</td>
            </tr>
          </tfoot>
        </table>

        <footer className="estimateDocFoot">
          <p className="estimateDocFootTitle">How this was calculated</p>
          <p className="estimateBasis">{portion.basis}</p>
          <p className="estimateDocNote">
            Computed in plain code from insurer-confirmed benefits, never by
            the AI model. This is an estimate, not a bill: the final amount
            depends on how the insurer processes the claim.
          </p>
        </footer>
      </article>
    </section>
  );
}
