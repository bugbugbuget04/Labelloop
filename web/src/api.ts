// Every call to the LabelLoop API goes through here.
// The API knows who you are from the login cookie. The browser sends it by itself; page
// code can't even read it (HttpOnly). Calls go to /api on this same site: Vercel (and
// Vite, when you run it locally) passes them on to the API, so the cookie stays
// "same-site" and the browser keeps it.

const BASE = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "");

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

async function call<T>(method: string, path: string,
                       body?: unknown, contentType = "application/json"): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = contentType;
  const res = await fetch(BASE + path, {
    method,
    headers,
    credentials: "same-origin",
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
  login: (email: string, password: string) => call<User>("POST", "/auth/login", { email, password }),
  logout: () => call<null>("POST", "/auth/logout"),
  me: () => call<User>("GET", "/auth/me"),
  projects: () => call<Project[]>("GET", "/projects"),
  createProject: (name: string, labels: string[]) =>
    call<Project>("POST", "/projects", { name, labels }),
  upload: (projectId: number, csv: string) =>
    call<{ inserted: number; skipped_duplicates: number; invalid: number }>(
      "POST", `/projects/${projectId}/items`, csv, "text/csv"),
  prelabel: (projectId: number, limit: number) =>
    call<{ labeled: number; failed: number; remaining_pending: number; labeler: string }>(
      "POST", `/projects/${projectId}/prelabel?limit=${limit}`),
  next: (projectId: number) =>
    call<Item | null>("POST", `/projects/${projectId}/queue/next`),
  review: (itemId: number, decision: string, finalLabel?: string) =>
    call<Item>("POST", `/items/${itemId}/review`,
      { decision, ...(finalLabel ? { final_label: finalLabel } : {}) }),
  stats: (projectId: number) =>
    call<Stats>("GET", `/projects/${projectId}/stats`),
};
