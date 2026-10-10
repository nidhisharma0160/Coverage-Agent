import type { CaseRecord } from "./types";

// Inlined into the exported JS bundle at build time (Next.js NEXT_PUBLIC_*
// behavior) — there is no runtime config step after that, so this must
// already be correct when `next build` runs for a real deployment. The
// bare "http://localhost:8000" fallback below is a LOCAL-DEV-ONLY default
// (see .env.local); a production build must set NEXT_PUBLIC_API_BASE_URL
// explicitly (.env.production, or the shell env at build time, which
// takes precedence over any developer's local .env.local) — see
// infra/README.md's deployment section. A build that silently falls back
// to this default in production fails in the browser, not at build time,
// which is why apiConfig.test.ts asserts the built-in fallback is never
// used for a deployed bundle.
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// fetch() rejects with a generic TypeError for both an unreachable host
// and a CORS block — browsers deliberately don't expose which, so this
// can only report "network or CORS", never pick one. That's still more
// accurate than guessing "the backend isn't running," which is what the
// previous message claimed.
async function getJson<T>(url: string): Promise<{ res: Response; body: T } | { res: Response }> {
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch (err: unknown) {
    throw new ApiError(
      `Network or CORS error: could not reach the Coverage Agent API at ${API_BASE_URL}. ` +
        (err instanceof Error ? err.message : String(err)),
    );
  }
  if (!res.ok) {
    return { res };
  }
  try {
    const body = (await res.json()) as T;
    return { res, body };
  } catch {
    throw new ApiError(
      `The Coverage Agent API returned an invalid response (not valid JSON) for ${url}.`,
      res.status,
    );
  }
}

export async function fetchCases(): Promise<CaseRecord[]> {
  const result = await getJson<CaseRecord[]>(`${API_BASE_URL}/cases`);
  if (!("body" in result)) {
    throw new ApiError(`Coverage Agent API returned HTTP ${result.res.status}.`, result.res.status);
  }
  return result.body;
}

export async function fetchCase(apptId: string): Promise<CaseRecord | null> {
  const url = `${API_BASE_URL}/cases/${encodeURIComponent(apptId)}`;
  const result = await getJson<CaseRecord>(url);
  if (!("body" in result)) {
    if (result.res.status === 404) {
      return null;
    }
    throw new ApiError(`Coverage Agent API returned HTTP ${result.res.status}.`, result.res.status);
  }
  return result.body;
}
