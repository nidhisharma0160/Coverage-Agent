export function formatTimestamp(value: string | null): string {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function formatToolName(tool: string): string {
  return tool
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

// Display-only rounding of an already-computed decimal string (e.g.
// calculator.py's intermediate "30.000") to two places. This formats a
// value that has already been calculated server-side — it never performs
// or alters any financial computation itself.
export function formatMoney(value: string | null): string {
  if (value === null) return "Unknown";
  const parsed = Number(value);
  if (Number.isNaN(parsed)) return value;
  return `$${parsed.toFixed(2)}`;
}
