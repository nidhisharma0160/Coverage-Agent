// Display identity for the insurer side of the simulated call: a readable
// name, a logo mark (see components/InsurerLogo.tsx), and a monogram
// fallback. Every demo scenario uses a fictional carrier, and no real
// carrier's name, logo, or brand colors are shown anywhere — the calls
// are simulated and nothing here is affiliated with or endorsed by any
// real carrier.
//
// Keyed on payer_id (HARBORVIEW_INCOMPLETE / NORTHBAY_UNSUPPORTED — our
// own synthetic fixture identifiers, see backend/fixtures/), not appt_id:
// payer_id is the field that actually identifies which insurer a case
// called, it's what the live public DynamoDB records use, and it stays
// correct even if a scenario's appt_id ever changes. This map is the
// ONLY place a payer_id is turned into a display name — nothing here
// derives a name from the payer_id string itself, so an unrecognized id
// always falls back to the generic identity rather than guessing.

export interface InsurerIdentity {
  name: string;
  monogram: string;
  mark: "harborview" | "northbay" | null;
}

const HARBORVIEW: InsurerIdentity = {
  name: "Harborview Dental (HD)",
  monogram: "HD",
  mark: "harborview",
};
const NORTHBAY: InsurerIdentity = {
  name: "Northbay Dental (NB)",
  monogram: "NB",
  mark: "northbay",
};

// A and C share one fictional carrier because they share one synthetic
// payer in the backend fixtures (HARBORVIEW_INCOMPLETE).
const IDENTITY_BY_PAYER_ID: Record<string, InsurerIdentity> = {
  HARBORVIEW_INCOMPLETE: HARBORVIEW,
  NORTHBAY_UNSUPPORTED: NORTHBAY,
};

// Any other payer id gets a neutral placeholder rather than a name
// derived from it, since a payer id string could in principle still
// contain a real carrier name (e.g. the pre-rename METLIFE_INCOMPLETE).
const GENERIC: InsurerIdentity = { name: "Insurance carrier", monogram: "IC", mark: null };

export const SIMULATED_INSURER_DISCLAIMER = "Simulated insurers. No affiliation with any carrier.";

export function insurerIdentityForPayerId(payerId: string | null | undefined): InsurerIdentity {
  return (payerId && IDENTITY_BY_PAYER_ID[payerId]) || GENERIC;
}

export function insurerNameForPayerId(payerId: string | null | undefined): string {
  return insurerIdentityForPayerId(payerId).name;
}
