import { describe, expect, it } from "vitest";
import { insurerIdentityForPayerId, insurerNameForPayerId, SIMULATED_INSURER_DISCLAIMER } from "./insurers";

describe("insurerIdentityForPayerId", () => {
  it("uses a fictional carrier identity for each approved payer id", () => {
    expect(insurerIdentityForPayerId("HARBORVIEW_INCOMPLETE")).toEqual({
      name: "Harborview Dental (HD)",
      monogram: "HD",
      mark: "harborview",
    });
    expect(insurerIdentityForPayerId("NORTHBAY_UNSUPPORTED")).toEqual({
      name: "Northbay Dental (NB)",
      monogram: "NB",
      mark: "northbay",
    });
  });

  it("falls back to a neutral placeholder, never a name derived from the payer id", () => {
    expect(insurerIdentityForPayerId("SOME_UNKNOWN_PAYER")).toEqual({
      name: "Insurance carrier",
      monogram: "IC",
      mark: null,
    });
    expect(insurerIdentityForPayerId(null)).toEqual({
      name: "Insurance carrier",
      monogram: "IC",
      mark: null,
    });
    expect(insurerIdentityForPayerId(undefined)).toEqual({
      name: "Insurance carrier",
      monogram: "IC",
      mark: null,
    });
  });
});

describe("insurerNameForPayerId", () => {
  it("maps the approved fictional carriers", () => {
    expect(insurerNameForPayerId("HARBORVIEW_INCOMPLETE")).toBe("Harborview Dental (HD)");
    expect(insurerNameForPayerId("NORTHBAY_UNSUPPORTED")).toBe("Northbay Dental (NB)");
  });

  it("never returns a known real carrier name for any input", () => {
    const realCarrierNames =
      /metlife|delta dental|cigna|aetna|guardian|ameritas|anthem|united ?healthcare/i;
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
