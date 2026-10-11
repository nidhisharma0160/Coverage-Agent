// Display identity for the insurer side of the simulated call: a readable
// name, a logo mark (see components/InsurerLogo.tsx) and a monogram
// fallback. Every demo scene uses a fictional carrier, and
// no carrier's real name, logo or brand colors are shown — the calls are
// simulated and nothing here is affiliated with or endorsed by any carrier.

export interface InsurerIdentity {
  name: string;
  monogram: string;
  mark: "tenvora" | "brevanta" | null;
}

// A and C share one fictional carrier because they share one synthetic
// payer in the backend fixtures (renamed to TENVORA_INCOMPLETE there).
const TENVORA: InsurerIdentity = { name: "Tenvora Insurance", monogram: "T", mark: "tenvora" };

const FICTIONAL_BY_CASE: Record<string, InsurerIdentity> = {
  "DEMO-A-SUCCESS": TENVORA,
  "DEMO-B-REFUSAL": { name: "Brevanta Insurance", monogram: "B", mark: "brevanta" },
  "DEMO-C-CONFLICT": TENVORA,
};

// Any other case gets a neutral placeholder rather than a name derived from
// its payer ID, since synthetic payer IDs can still contain real carrier
// names (e.g. METLIFE_INCOMPLETE).
const GENERIC: InsurerIdentity = { name: "Insurance carrier", monogram: "IC", mark: null };

export const INSURER_DISCLAIMER = "Simulated insurers. No affiliation with any carrier.";

export function insurerIdentity(apptId: string | null | undefined): InsurerIdentity {
  return (apptId && FICTIONAL_BY_CASE[apptId]) || GENERIC;
}
