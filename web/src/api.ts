// Every call to the LabelLoop API goes through here.
// The API knows who you are from the X-User-Id header (the demo stand-in for a login).

const BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export type User = { id: number; name: string; role: string };
export type Project = { id: number; name: string; labels: string[] };
export type Item = {
  id: number;
  project_id: number;
  text: string;
  status: string;
  labels: string[];
  ai_label: string | null; // null = the AI couldn't label it: label it yourself
  ai_confidence: number | null;
  review: { decision: string; final_label: string | null } | null;
};
export type Stats = {
  total: number;
  by_status: Record<string, number>;
  reviewed: number;
  agreement_pct: number | null;
  human_only: number;
  confusion: { ai_label: string; final_label: string; count: number }[];
  per_reviewer: { reviewer_id: number; name: string; reviewed: number }[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(userId: number | null, method: string, path: string,
                       body?: unknown, contentType = "application/json"): Promise<T> {
  const headers: Record<string, string> = {};
  if (userId !== null) headers["X-User-Id"] = String(userId);
  if (body !== undefined) headers["Content-Type"] = contentType;
  const res = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined
      : contentType === "application/json" ? JSON.stringify(body) : (body as BodyInit),
  });
  if (res.status === 204) return null as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `request failed (${res.status})`;
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export const api = {
  users: () => call<User[]>(null, "GET", "/users"),
  projects: (u: number) => call<Project[]>(u, "GET", "/projects"),
  createProject: (u: number, name: string, labels: string[]) =>
    call<Project>(u, "POST", "/projects", { name, labels }),
  upload: (u: number, projectId: number, csv: string) =>
    call<{ inserted: number; skipped_duplicates: number; invalid: number }>(
      u, "POST", `/projects/${projectId}/items`, csv, "text/csv"),
  prelabel: (u: number, projectId: number, limit: number) =>
    call<{ labeled: number; failed: number; remaining_pending: number; labeler: string }>(
      u, "POST", `/projects/${projectId}/prelabel?limit=${limit}`),
  next: (u: number, projectId: number) =>
    call<Item | null>(u, "POST", `/projects/${projectId}/queue/next`),
  review: (u: number, itemId: number, decision: string, finalLabel?: string) =>
    call<Item>(u, "POST", `/items/${itemId}/review`,
      { decision, ...(finalLabel ? { final_label: finalLabel } : {}) }),
  stats: (u: number, projectId: number) =>
    call<Stats>(u, "GET", `/projects/${projectId}/stats`),
};
