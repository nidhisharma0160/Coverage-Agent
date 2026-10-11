"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { fetchCase, ApiError } from "@/lib/api";
import type { CaseRecord } from "@/lib/types";
import { StatusBadge } from "@/components/StatusBadge";
import { DataSourceBadge } from "@/components/DataSourceBadge";
import { OutcomeSummaryCard } from "@/components/OutcomeSummaryCard";
import { OutcomeSummaryBanner } from "@/components/OutcomeSummaryBanner";
import { ToolTimeline } from "@/components/ToolTimeline";
import { VerifiedBenefitPanel } from "@/components/VerifiedBenefitPanel";
import { EstimatePanel } from "@/components/EstimatePanel";
import { EscalationPanel } from "@/components/EscalationPanel";
import { MismatchPanel } from "@/components/MismatchPanel";
import { PmWriteBackCard } from "@/components/PmWriteBackCard";
import { LoadingState, ErrorState } from "@/components/StateBlocks";
import { findTraceEntry } from "@/lib/trace";
import { insurerNameForPayerId } from "@/lib/insurers";

// Split out of page.tsx (Phase 6 static export) so page.tsx itself can
// stay a Server Component and export generateStaticParams — a "use
// client" file cannot also export generateStaticParams. All the actual
// rendering logic lives here, unchanged; page.tsx just mounts it.
export default function CaseDetailClient() {
  const params = useParams<{ apptId: string }>();
  const apptId = decodeURIComponent(params.apptId);

  return (
    <main className="page">
      <header className="pageHero">
        <div className="pageHeroInner">
          <Link href="/dashboard" className="backLink">
            ← Back to case list
          </Link>
          <p className="pageKicker">Case record</p>
          <h1 className="pageTitle pageTitleMono">{apptId}</h1>
        </div>
      </header>
      <div className="pageBody">
        {/* key={apptId}: remounts on navigation to a different case, so
            loading/error state always starts fresh without needing an
            imperative reset inside the effect below. */}
        <CaseDetailLoader key={apptId} apptId={apptId} />
      </div>
    </main>
  );
}

function CaseDetailLoader({ apptId }: { apptId: string }) {
  const [record, setRecord] = useState<CaseRecord | null | undefined>(
    undefined,
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchCase(apptId)
      .then((data) => {
        if (!cancelled) setRecord(data);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Failed to load case.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, [apptId]);

  if (error) return <ErrorState message={error} />;
  if (record === undefined) return <LoadingState label={`Loading case ${apptId}…`} />;
  if (record === null) {
    return (
      <ErrorState message={`No case found for appointment ID "${apptId}".`} />
    );
  }
  return <CaseDetail record={record} />;
}

function CaseDetail({ record }: { record: CaseRecord }) {
  const eligibilityEntry = findTraceEntry(record.trace, "check_eligibility");
  const phoneEntry = findTraceEntry(record.trace, "phone_insurer");

  return (
    <>
      <section className="caseSummary" aria-label="Case summary">
        <dl className="caseSummaryFields">
          <div>
            <dt className="fieldLabel">Payer</dt>
            <dd className="caseSummaryValue">{insurerNameForPayerId(record.payer_id)}</dd>
          </div>
          <div>
            <dt className="fieldLabel">Procedure</dt>
            <dd className="caseSummaryValue">
              {record.procedure_codes?.join(", ") ?? "Unknown procedure"}
            </dd>
          </div>
        </dl>
        <div className="caseSummaryBadges">
          <StatusBadge status={record.status} />
          <DataSourceBadge dataSource={record.data_source} />
        </div>
      </section>

      {record.data_source === "synthetic_demo" && (
        <p className="demoBanner">
          This case uses synthetic fixtures and a simulated insurer phone
          call. Not a real payer, not a real phone call, not a real
          patient.
        </p>
      )}

      <OutcomeSummaryBanner record={record} />

      <OutcomeSummaryCard
        title="Eligibility check outcome"
        entry={eligibilityEntry}
        notAttemptedLabel="Electronic eligibility was not attempted for this case."
      />

      <OutcomeSummaryCard
        title="Insurer phone verification outcome"
        simulatedLabel="SIMULATED INSURER CALL"
        entry={phoneEntry}
        notAttemptedLabel="Phone verification was not attempted for this case."
      />

      <div className="card">
        <h2 className="cardTitle">Agent tool-call timeline</h2>
        <ToolTimeline trace={record.trace} plannerSource={record.planner_source} />
      </div>

      {record.verified_benefit && (
        <VerifiedBenefitPanel benefit={record.verified_benefit} />
      )}

      {record.patient_portion && (
        <EstimatePanel
          portion={record.patient_portion}
          apptId={record.appt_id}
          payerId={record.payer_id}
          procedureCodes={record.procedure_codes}
          issuedAt={record.updated_at}
        />
      )}

      {record.escalation && (
        <EscalationPanel escalation={record.escalation} />
      )}

      {record.escalation && (
        <MismatchPanel mismatches={record.escalation.mismatches} />
      )}

      <PmWriteBackCard completed={record.pm_write_back_completed} />
    </>
  );
}
