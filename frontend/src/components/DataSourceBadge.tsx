import type { DataSourceType } from "@/lib/types";

export function DataSourceBadge({
  dataSource,
}: {
  dataSource: DataSourceType | null;
}) {
  if (dataSource === "synthetic_demo") {
    return (
      <span className="badge badgeSynthetic">Synthetic demo data</span>
    );
  }
  if (dataSource === "real_source") {
    return <span className="badge badgeReal">Real source</span>;
  }
  return <span className="badge badgeInProgress">Unknown source</span>;
}
