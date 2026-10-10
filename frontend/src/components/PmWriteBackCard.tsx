// Explicit, persisted evidence only (CaseRecord.pm_write_back_completed,
// set by agent.py only right after pm_client.write_record() returns
// without raising) — never inferred from status === "verified".
export function PmWriteBackCard({ completed }: { completed: boolean }) {
  return (
    <div className="card">
      <h2 className="cardTitle">Mock practice-management write-back</h2>
      {completed ? (
        <p className="fieldValue">
          <span className="badge badgeVerified">Write-back completed</span>{" "}
          A record was written to the mock practice-management system for
          this case.
        </p>
      ) : (
        <p className="fieldValue">
          <span className="badge badgeInProgress">No write-back</span> No
          practice-management write-back has been recorded for this case.
        </p>
      )}
    </div>
  );
}
