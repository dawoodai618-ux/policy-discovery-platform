// The browser's view of the policy API (B3 transport). One module owns every call, so the
// wire shape is asserted in one place rather than re-guessed at each call site.
//
// Two rules the UI inherits and must not break:
//
//  * **No request carries a tenant.** Scope is derived server-side from the session (ADR-020/022).
//    There is deliberately no tenant parameter here to pass one through even by accident.
//  * **Claims arrive verified.** The API never returns an unverified claim (ADR-004/047), so the
//    UI has no "pending verification" state to render and cannot leak one.

export interface ApiClaim {
  text: string;
  citation_anchor_ids: string[];
  confidence: number | null;
  data: { value: string; unit: string | null; anchor_id: string }[];
}

export interface ApiAnswer {
  abstained: boolean;
  reason: string | null;
  claims: ApiClaim[];
  ai_disclosure: string;
  model_stamp: string;
  cache_hit: boolean;
  rights_dropped_anchor_ids: string[];
}

export interface ApiPassage {
  id: string;
  anchor_id: string;
  text: string;
  kind: string;
  parse_version: number;
  manifestation_id: string;
}

export interface ApiSearchResult {
  passages: ApiPassage[];
  total: number;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Base URL of the API. Configured at build time; defaults to a local dev server. */
export const API_BASE =
  (typeof process !== "undefined" && process.env?.NEXT_PUBLIC_API_BASE) || "http://localhost:8000";

function authHeaders(session: string): Record<string, string> {
  return { Authorization: `Bearer ${session}`, "Content-Type": "application/json" };
}

async function post<T>(path: string, session: string, body: unknown): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: authHeaders(session),
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    // 401/403/429 are all meaningful to the UI (sign-in, plan, quota) and must not be
    // flattened into a generic failure.
    throw new ApiError(response.status, `${path} failed: ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function search(session: string, query: string, topK = 10): Promise<ApiSearchResult> {
  return post<ApiSearchResult>("/v1/search", session, { query, top_k: topK });
}

export async function ask(session: string, query: string, topK = 5): Promise<ApiAnswer> {
  return post<ApiAnswer>("/v1/ask", session, { query, top_k: topK });
}

export async function getPassage(session: string, passageId: string): Promise<ApiPassage | null> {
  const response = await fetch(`${API_BASE}/v1/passages/${encodeURIComponent(passageId)}`, {
    headers: authHeaders(session),
  });
  // 404 covers both "absent" and "not yours" by design — the API refuses to be an existence
  // oracle (G1), so the UI must treat them identically and not probe further.
  if (response.status === 404) return null;
  if (!response.ok) throw new ApiError(response.status, `passage fetch failed: ${response.status}`);
  return (await response.json()) as ApiPassage;
}

export async function interactionDisclosure(): Promise<string> {
  const response = await fetch(`${API_BASE}/v1/disclosure`);
  if (!response.ok) return "";
  return ((await response.json()) as { notice: string }).notice;
}
