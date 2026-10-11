import Link from "next/link";
import type { CaseRecord } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";
import { DataSourceBadge } from "./DataSourceBadge";
import { formatTimestamp } from "@/lib/format";
import { insurerNameForPayerId } from "@/lib/insurers";

export function CaseListTable({ cases }: { cases: CaseRecord[] }) {
  return (
    <div className="tableWrapper" role="region" aria-label="Case list" tabIndex={0}>
      <table className="caseTable">
        <caption className="visuallyHidden">
          Coverage Agent case list, one row per appointment
        </caption>
        <thead>
          <tr>
            <th scope="col">Appointment ID</th>
            <th scope="col">Payer</th>
            <th scope="col">Procedure</th>
            <th scope="col">Status</th>
            <th scope="col">Data source</th>
            <th scope="col">Last updated</th>
          </tr>
        </thead>
        <tbody>
          {cases.map((c) => (
            <tr key={c.appt_id}>
              <td>
                <Link
                  href={`/cases/${encodeURIComponent(c.appt_id)}`}
                  className="caseRowLink"
                >
                  {c.appt_id}
                </Link>
              </td>
              <td>{insurerNameForPayerId(c.payer_id)}</td>
              <td>{c.procedure_codes?.join(", ") ?? "-"}</td>
              <td>
                <StatusBadge status={c.status} />
              </td>
              <td>
                <DataSourceBadge dataSource={c.data_source} />
              </td>
              <td>{formatTimestamp(c.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
