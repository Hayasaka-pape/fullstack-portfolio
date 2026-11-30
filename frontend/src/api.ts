export type Status = "todo" | "doing" | "done";
export type Priority = "low" | "medium" | "high";

export interface User { id: number; email: string; name: string }
export interface Project { id: number; name: string; description: string; owner_id: number; created_at: string }
export interface ProjectDetail extends Project { members: User[] }
export interface Task {
  id: number; project_id: number; title: string; description: string;
  status: Status; priority: Priority; assignee_id: number | null; due_date: string | null;
  created_by: number; created_at: string; updated_at: string;
}
export interface TaskPage { items: Task[]; total: number }
export interface Comment { id: number; task_id: number; author_id: number; body: string; created_at: string }

const TOKEN_KEY = "taskboard_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) =>
  t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY);

// The JWT "sub" claim is the user id (used only to hide owner-only buttons; the API enforces it).
export function currentUserId(): number | null {
  const t = getToken();
  if (!t) return null;
  try {
    const payload = t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return Number(JSON.parse(atob(payload)).sub);
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

// Called on 401 so the app can drop back to the login screen.
let onUnauthorized = () => {};
export const setOnUnauthorized = (fn: () => void) => { onUnauthorized = fn; };

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) {
      setToken(null);
      onUnauthorized();
    }
    // FastAPI: detail is a string, or a list of {msg, loc} for 422 validation errors.
    const d = data?.detail;
    const msg = Array.isArray(d)
      ? d.map((e: { loc?: unknown[]; msg: string }) => `${e.loc?.at(-1) ?? ""}: ${e.msg}`).join(", ")
      : d ?? res.statusText;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}
