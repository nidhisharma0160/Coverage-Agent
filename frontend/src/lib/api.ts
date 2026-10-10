import type { CaseRecord } from "./types";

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

export async function fetchCases(): Promise<CaseRecord[]> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/cases`, { cache: "no-store" });
  } catch {
    throw new ApiError(
      "Could not reach the Coverage Agent API. Is the backend running?",
    );
  }
  if (!res.ok) {
    throw new ApiError(`Failed to load cases (HTTP ${res.status}).`, res.status);
  }
  return res.json() as Promise<CaseRecord[]>;
}

export async function fetchCase(apptId: string): Promise<CaseRecord | null> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/cases/${encodeURIComponent(apptId)}`, {
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Could not reach the Coverage Agent API. Is the backend running?",
    );
  }
  if (res.status === 404) {
    return null;
  }
  if (!res.ok) {
    throw new ApiError(`Failed to load case (HTTP ${res.status}).`, res.status);
  }
  return res.json() as Promise<CaseRecord>;
}
