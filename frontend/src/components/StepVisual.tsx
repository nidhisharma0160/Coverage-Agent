"use client";

import { motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";
import type { CaseRecord } from "@/lib/types";
import { LogoMark } from "./Logo";

// Animated, decorative illustration of what the agent is doing in the
// current (non-call) step. Everything here is derived from the recorded
// CaseRecord; the step's text, panels and status above/below stay the
// accessible source of truth, so this whole block is aria-hidden.
//
// Timing: while the replay is playing, each beat lands within the step's
// on-screen duration (the auto-advance timer); when stepping manually it
// plays a faster version so the result is visible right away.

const ease = [0.22, 1, 0.36, 1] as const;

const SHORT_FIELD: Record<string, string> = {
  active: "Plan active",
  covered: "Procedure covered",
  coinsurance_percent: "Plan pays",
  deductible_remaining: "Deductible left",
  annual_max_remaining: "Annual max left",
  copay: "Copay",
  out_of_pocket_max_remaining: "Out-of-pocket left",
};

function formatValue(field: string, value: string | boolean | null): string {
  if (value === null) return "-";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  const n = Number(value);
  if (Number.isNaN(n)) return value;
  if (field === "coinsurance_percent") return `${Math.round(n * 100)}%`;
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

function Node({ icon, title, sub }: { icon: ReactNode; title: string; sub: string }) {
  return (
    <div className="vizNode">
      <span className="vizNodeIcon">{icon}</span>
      <span className="vizNodeTitle">{title}</span>
      <span className="vizNodeSub">{sub}</span>
    </div>
  );
}

function Packets({ live, reverse = false }: { live: boolean; reverse?: boolean }) {
  const reduce = useReducedMotion();
  return (
    <div className="vizWire">
      <span className="vizWireLine" />
      {live &&
        !reduce &&
        Array.from({ length: 4 }, (_, i) => (
          <motion.span
            key={i}
            className="vizWireDot"
            initial={{ left: reverse ? "100%" : "0%", opacity: 0 }}
            animate={{
              left: reverse ? ["100%", "0%"] : ["0%", "100%"],
              opacity: [0, 1, 1, 0],
            }}
            transition={{ duration: 1.2, delay: i * 0.25, repeat: 2, ease: "linear" }}
          />
        ))}
    </div>
  );
}

function ResultChip({
  tone,
  children,
  delay,
}: {
  tone: "good" | "warn" | "bad";
  children: ReactNode;
  delay: number;
}) {
  return (
    <motion.span
      className={`vizResult vizResult-${tone}`}
      initial={{ opacity: 0, scale: 0.85, y: 8 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      transition={{ duration: 0.5, ease, delay }}
    >
      <span className="vizResultDot" />
      {children}
    </motion.span>
  );
}

const agentIcon = <LogoMark className="vizLogo" />;

function svgIcon(path: ReactNode) {
  return (
    <svg viewBox="0 0 24 24" className="vizIcon">
      {path}
    </svg>
  );
}

function EligibilityViz({ record, outcome, pace }: { record: CaseRecord; outcome: string; pace: number }) {
  const phoned = record.trace.some((t) => t.tool === "phone_insurer");
  let tone: "good" | "warn" | "bad" = "good";
  let result = "Full benefits returned";
  if (outcome.includes("unsupported")) {
    tone = "warn";
    result = "No electronic check, call needed";
  } else if (outcome.includes("rejected")) {
    tone = "bad";
    result = "Member not found";
  } else if (outcome.includes("garbage") || outcome.includes("transient")) {
    tone = "warn";
    result = "Unusable response, call needed";
  } else if (phoned) {
    tone = "warn";
    result = "Plan active, benefits incomplete. Call needed";
  }

  return (
    <div className="viz">
      <div className="vizFlow">
        <Node icon={agentIcon} title="Coverage Agent" sub="Sends 270 request" />
        <Packets live />
        <Node
          icon={svgIcon(
            <>
              <rect x="4" y="4" width="16" height="16" rx="3" />
              <path d="M8 9h8M8 12h8M8 15h5" />
            </>,
          )}
          title="Stedi eligibility API"
          sub="Returns 271 response"
        />
      </div>
      <div className="vizResponse">
        {["Subscriber", "Plan status", "Coinsurance", "Deductible", "Annual max"].map((row, i) => (
          <motion.div
            key={row}
            className="vizResponseRow"
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.4, ease, delay: (1.2 + i * 0.25) * pace }}
          >
            <span>{row}</span>
            <motion.span
              className="vizSkeleton"
              initial={{ width: 0 }}
              animate={{ width: `${40 + ((i * 23) % 45)}%` }}
              transition={{ duration: 0.6, ease, delay: (1.35 + i * 0.25) * pace }}
            />
          </motion.div>
        ))}
      </div>
      <ResultChip tone={tone} delay={2.8 * pace}>
        {result}
      </ResultChip>
    </div>
  );
}

export interface ComparisonRow {
  field: string;
  agent: string;
  insurer: string;
  ok: boolean;
}

// Field-by-field check of the agent's reading against what the insurer
// confirmed. Shared by the demo replay (rows from the case record) and the
// home page snapshot (fixed rows from the success scenario).
export function ComparisonViz({
  rows,
  rejected,
  pace,
}: {
  rows: ComparisonRow[];
  rejected: boolean;
  pace: number;
}) {
  return (
    <div className="viz">
      <div className="vizCompareHead">
        <span>Field</span>
        <span>Agent&apos;s reading</span>
        <span>Insurer confirmed</span>
        <span />
      </div>
      <div className="vizCompare">
        {rows.map((row, i) => (
          <motion.div
            key={row.field}
            className={"vizCompareRow" + (row.ok ? "" : " vizCompareRowBad")}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, ease, delay: (0.2 + i * 0.45) * pace }}
          >
            <span className="vizCompareField">{SHORT_FIELD[row.field] ?? row.field}</span>
            <span>{row.agent}</span>
            <span>{row.insurer}</span>
            <motion.span
              className={"vizMark " + (row.ok ? "vizMarkOk" : "vizMarkBad")}
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              transition={{ type: "spring", stiffness: 420, damping: 18, delay: (0.55 + i * 0.45) * pace }}
            >
              {row.ok ? "✓" : "✕"}
            </motion.span>
          </motion.div>
        ))}
        <motion.span
          className="vizScan"
          initial={{ top: "0%", opacity: 0 }}
          animate={{ top: ["0%", "100%"], opacity: [0, 1, 0] }}
          transition={{ duration: Math.max(rows.length * 0.45, 0.6) * pace + 0.4, ease: "linear" }}
        />
      </div>
      <ResultChip tone={rejected ? "bad" : "good"} delay={(0.8 + rows.length * 0.45) * pace}>
        {rejected ? "Mismatch: case locked, nothing written" : "Every field matches the insurer"}
      </ResultChip>
    </div>
  );
}

function SubmitViz({ record, outcome, pace }: { record: CaseRecord; outcome: string; pace: number }) {
  const rejected = outcome.includes("REJECTED");
  const mismatches = record.escalation?.mismatches ?? [];
  const rows: ComparisonRow[] = rejected
    ? mismatches.map((m) => ({
        field: m.field,
        agent: formatValue(m.field, m.model_value),
        insurer: formatValue(m.field, m.payer_value),
        ok: false,
      }))
    : (["active", "covered", "coinsurance_percent", "deductible_remaining", "annual_max_remaining"] as const)
        .filter((f) => record.verified_benefit && record.verified_benefit[f] !== null)
        .map((f) => {
          const v = formatValue(f, record.verified_benefit ? record.verified_benefit[f] : null);
          return { field: f, agent: v, insurer: v, ok: true };
        });
  return <ComparisonViz rows={rows} rejected={rejected} pace={pace} />;
}

function WriteViz({ pace }: { pace: number }) {
  return (
    <div className="viz">
      <div className="vizFlow">
        <Node
          icon={svgIcon(
            <>
              <rect x="5" y="3" width="14" height="18" rx="2.5" />
              <path d="M9 8h6M9 12h6M9 16h3" />
            </>,
          )}
          title="Verified record"
          sub="Estimate computed in code"
        />
        <Packets live />
        <Node
          icon={svgIcon(
            <>
              <ellipse cx="12" cy="6" rx="7" ry="2.5" />
              <path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5" />
            </>,
          )}
          title="Practice system"
          sub="Mock write-back"
        />
      </div>
      <div className="vizProgress">
        <motion.span
          initial={{ width: "0%" }}
          animate={{ width: "100%" }}
          transition={{ duration: 2.4 * pace, ease }}
        />
      </div>
      <ResultChip tone="good" delay={2.6 * pace}>
        Saved to the practice system
      </ResultChip>
    </div>
  );
}

const ESCALATION_REASON: Record<string, string> = {
  rep_refused: "Rep declined an automated caller",
  field_mismatch: "Agent's reading didn't match the insurer",
  hold_timeout: "Hold ran past the time limit",
  rejected_member: "Member not found",
  coverage_inactive: "Coverage inactive",
  non_covered: "Procedure not covered",
};

function EscalateViz({ record, pace }: { record: CaseRecord; pace: number }) {
  const code = record.escalation?.code ?? "";
  const reason = ESCALATION_REASON[code] ?? "Needs a human decision";
  const items = record.escalation?.checklist.length ?? 0;
  return (
    <div className="viz">
      <div className="vizFlow">
        <motion.div
          initial={{ x: 0 }}
          animate={{ x: [0, 12, 0] }}
          transition={{ duration: 1.2 * pace + 0.3, ease, delay: 0.3 * pace }}
        >
          <Node icon={agentIcon} title="Coverage Agent" sub="Stops, no guessing" />
        </motion.div>
        <Packets live />
        <Node
          icon={svgIcon(
            <>
              <circle cx="12" cy="8" r="3.5" />
              <path d="M5 20a7 7 0 0 1 14 0" />
            </>,
          )}
          title="Coordinator queue"
          sub={`${items} follow-up item${items === 1 ? "" : "s"}`}
        />
      </div>
      <ResultChip tone="warn" delay={1.8 * pace}>
        Handed off: {reason}
      </ResultChip>
    </div>
  );
}

export function StepVisual({
  tool,
  outcome,
  record,
  playing,
}: {
  tool: string;
  outcome: string;
  record: CaseRecord;
  playing: boolean;
}) {
  const pace = playing ? 1 : 0.35;
  let body: ReactNode = null;
  if (tool === "check_eligibility") body = <EligibilityViz record={record} outcome={outcome} pace={pace} />;
  else if (tool === "submit_coverage") body = <SubmitViz record={record} outcome={outcome} pace={pace} />;
  else if (tool === "write_record") body = <WriteViz pace={pace} />;
  else if (tool === "escalate") body = <EscalateViz record={record} pace={pace} />;
  if (!body) return null;
  return (
    <div className="stepVisual" aria-hidden="true">
      {body}
    </div>
  );
}
