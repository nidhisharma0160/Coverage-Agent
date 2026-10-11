// Fictional insurer display names for the public simulated demo — a
// Responsible AI requirement: the demo must never show or imply a real
// carrier name. Internal payer_id values (HARBORVIEW_INCOMPLETE,
// NORTHBAY_UNSUPPORTED) are our own synthetic fixture identifiers, not
// real payer IDs — see backend/fixtures/. This map is the ONLY place a
// payer_id is turned into a display name; nothing here derives a name
// from the payer_id string itself, so an unrecognized id always falls
// back to the generic label rather than guessing.
const INSURER_NAMES: Record<string, string> = {
  HARBORVIEW_INCOMPLETE: "Harborview Dental (HD)",
  NORTHBAY_UNSUPPORTED: "Northbay Dental (NB)",
};

const UNKNOWN_CARRIER_LABEL = "Insurance carrier";

export function insurerNameForPayerId(payerId: string | null | undefined): string {
  if (!payerId) return UNKNOWN_CARRIER_LABEL;
  return INSURER_NAMES[payerId] ?? UNKNOWN_CARRIER_LABEL;
}

export const SIMULATED_INSURER_DISCLAIMER = "Simulated insurers. No affiliation with any carrier.";
