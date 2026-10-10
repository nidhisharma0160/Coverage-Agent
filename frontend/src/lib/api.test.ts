import { describe, expect, it, vi, afterEach } from "vitest";

// Regression coverage for the real production bug this guards against:
// fetchCase/fetchCases silently built their request URL from a
// NEXT_PUBLIC_API_BASE_URL that was never set in the build environment,
// so the deployed bundle baked in the http://localhost:8000 dev fallback
// — invisible to every other test in this repo, since they all mock
// "@/lib/api" entirely rather than exercising this module's own fetch
// call. These tests import the real module and assert what URL it
// actually calls.

const PRODUCTION_API_URL = "https://vj13ynhba8.execute-api.us-west-2.amazonaws.com";
const ORIGINAL_ENV = process.env.NEXT_PUBLIC_API_BASE_URL;

afterEach(() => {
  process.env.NEXT_PUBLIC_API_BASE_URL = ORIGINAL_ENV;
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function loadApiWith(baseUrl: string | undefined) {
  vi.resetModules();
  if (baseUrl === undefined) {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
  } else {
    process.env.NEXT_PUBLIC_API_BASE_URL = baseUrl;
  }
  return import("./api");
}

function okJsonFetch(body: unknown) {
  return vi.fn().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve(body) });
}

describe("fetchCases/fetchCase call the configured production API, not localhost", () => {
  it("fetchCases requests <API_BASE_URL>/cases against the real production URL", async () => {
    const fetchMock = okJsonFetch([]);
    vi.stubGlobal("fetch", fetchMock);

    const { fetchCases } = await loadApiWith(PRODUCTION_API_URL);
    await fetchCases();

    expect(fetchMock).toHaveBeenCalledWith(`${PRODUCTION_API_URL}/cases`, expect.anything());
  });

  it.each(["DEMO-A-SUCCESS", "DEMO-B-REFUSAL", "DEMO-C-CONFLICT"])(
    "fetchCase(%s) requests the production API's /cases/%s path for every scenario",
    async (apptId) => {
      const fetchMock = okJsonFetch({ appt_id: apptId });
      vi.stubGlobal("fetch", fetchMock);

      const { fetchCase } = await loadApiWith(PRODUCTION_API_URL);
      await fetchCase(apptId);

      expect(fetchMock).toHaveBeenCalledWith(
        `${PRODUCTION_API_URL}/cases/${apptId}`,
        expect.anything(),
      );
    },
  );

  it("falls back to the localhost dev default ONLY when NEXT_PUBLIC_API_BASE_URL is genuinely unset", async () => {
    const fetchMock = okJsonFetch([]);
    vi.stubGlobal("fetch", fetchMock);

    const { fetchCases } = await loadApiWith(undefined);
    await fetchCases();

    expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/cases", expect.anything());
  });

  it("never falls back to localhost once a production base URL is configured", async () => {
    const fetchMock = okJsonFetch([]);
    vi.stubGlobal("fetch", fetchMock);

    const { fetchCases } = await loadApiWith(PRODUCTION_API_URL);
    await fetchCases();

    const calledUrl = fetchMock.mock.calls[0][0] as string;
    expect(calledUrl).not.toContain("localhost");
  });
});

describe("fetchCases/fetchCase error handling distinguishes failure modes", () => {
  it("a network/CORS failure throws an ApiError naming network/CORS, not a generic crash", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const { fetchCases, ApiError } = await loadApiWith(PRODUCTION_API_URL);

    await expect(fetchCases()).rejects.toBeInstanceOf(ApiError);
    await expect(fetchCases()).rejects.toMatchObject({
      message: expect.stringMatching(/network or cors/i),
    });
  });

  it("an HTTP error status throws an ApiError naming the status code", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 500, json: () => Promise.resolve({}) }),
    );
    const { fetchCases } = await loadApiWith(PRODUCTION_API_URL);

    await expect(fetchCases()).rejects.toMatchObject({
      message: expect.stringMatching(/http 500/i),
      status: 500,
    });
  });

  it("fetchCase returns null (not an error) on 404 — a missing case is distinct from a failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 404, json: () => Promise.resolve({}) }),
    );
    const { fetchCase } = await loadApiWith(PRODUCTION_API_URL);

    await expect(fetchCase("NOT-A-REAL-CASE")).resolves.toBeNull();
  });

  it("invalid JSON in an otherwise-ok response throws an ApiError naming it as an invalid response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.reject(new SyntaxError("Unexpected token <")),
      }),
    );
    const { fetchCases } = await loadApiWith(PRODUCTION_API_URL);

    await expect(fetchCases()).rejects.toMatchObject({
      message: expect.stringMatching(/invalid response/i),
    });
  });
});
