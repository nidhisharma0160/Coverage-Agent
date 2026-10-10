import type { EscalationReason } from "@/lib/types";

export function EscalationPanel({
  escalation,
}: {
  escalation: EscalationReason;
}) {
  return (
    <div className="card">
      <h2 className="cardTitle">Escalation</h2>
      <div className="fieldGrid" style={{ marginBottom: "0.75rem" }}>
        <div>
          <div className="fieldLabel">Reason code</div>
          <div className="fieldValue">{escalation.code}</div>
        </div>
      </div>
      <p className="fieldValue" style={{ marginBottom: "0.75rem" }}>
        {escalation.message}
      </p>
      {escalation.disputed_fields.length > 0 && (
        <p className="fieldValue" style={{ marginBottom: "0.75rem" }}>
          <strong>Disputed field(s):</strong>{" "}
          {escalation.disputed_fields.join(", ")}
        </p>
      )}
      {escalation.checklist.length > 0 && (
        <>
          <div className="fieldLabel">Follow-up checklist</div>
          <ul className="checklist">
            {escalation.checklist.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
