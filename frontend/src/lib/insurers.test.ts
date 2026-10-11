import { describe, expect, it } from "vitest";
import { insurerIdentity } from "./insurers";

describe("insurerIdentity", () => {
  it("uses a fictional carrier for every demo scene", () => {
    expect(insurerIdentity("DEMO-A-SUCCESS").name).toBe("Tenvora Insurance");
    expect(insurerIdentity("DEMO-B-REFUSAL").name).toBe("Brevanta Insurance");
    // Same synthetic payer as the success scene in the backend fixtures.
    expect(insurerIdentity("DEMO-C-CONFLICT").name).toBe("Tenvora Insurance");
  });

  it("falls back to a neutral placeholder, never a name from the payer ID", () => {
    expect(insurerIdentity("SOME-OTHER-CASE")).toEqual({
      name: "Insurance carrier",
      monogram: "IC",
      mark: null,
    });
    expect(insurerIdentity(null).name).toBe("Insurance carrier");
  });
});
