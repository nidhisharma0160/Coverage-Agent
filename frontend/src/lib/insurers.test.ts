import { describe, expect, it } from "vitest";
import { insurerNameForPayerId, SIMULATED_INSURER_DISCLAIMER } from "./insurers";

describe("insurerNameForPayerId", () => {
  it("maps the approved fictional carriers", () => {
    expect(insurerNameForPayerId("HARBORVIEW_INCOMPLETE")).toBe("Harborview Dental (HD)");
    expect(insurerNameForPayerId("NORTHBAY_UNSUPPORTED")).toBe("Northbay Dental (NB)");
  });

  it("never derives a name from an unrecognized payer id — falls back to the generic label", () => {
    expect(insurerNameForPayerId("SOME_UNKNOWN_PAYER")).toBe("Insurance carrier");
    expect(insurerNameForPayerId(null)).toBe("Insurance carrier");
    expect(insurerNameForPayerId(undefined)).toBe("Insurance carrier");
  });

  it("never returns a known real carrier name for any input", () => {
    const realCarrierNames = /metlife|delta dental|cigna|aetna|guardian|ameritas|anthem|united ?healthcare/i;
    const sampleInputs = [
      "HARBORVIEW_INCOMPLETE",
      "NORTHBAY_UNSUPPORTED",
      "METLIFE_INCOMPLETE",
      "DELTA_UNSUPPORTED",
      null,
      undefined,
      "",
    ];
    for (const input of sampleInputs) {
      expect(insurerNameForPayerId(input)).not.toMatch(realCarrierNames);
    }
  });
});

describe("SIMULATED_INSURER_DISCLAIMER", () => {
  it("is the exact approved disclaimer text", () => {
    expect(SIMULATED_INSURER_DISCLAIMER).toBe("Simulated insurers. No affiliation with any carrier.");
  });
});
