export type JobStatus = "pending" | "running" | "done" | "failed";

export interface JobSummary {
  id: number;
  filename: string;
  status: JobStatus;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface ColumnStats {
  name: string;
  count: number;
  unique: number;
  numeric: boolean;
  sum: number | null;
  mean: number | null;
  min: number | null;
  max: number | null;
}

export interface JobDetail extends JobSummary {
  result: { rows: number; columns: ColumnStats[] } | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  // JSON でない応答（Redis 停止時の 500 やプロキシの 502 など）は
  // res.json() が SyntaxError になるため、空の本文として扱う
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`);
  }
  return body as T;
}

export const listJobs = () => request<JobSummary[]>("/jobs");

export const getJob = (id: number) => request<JobDetail>(`/jobs/${id}`);

export function uploadCsv(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<{ id: number; status: JobStatus }>("/jobs", { method: "POST", body: form });
}

export const downloadUrl = (id: number) => `/api/jobs/${id}/download`;

export const isFinished = (status: JobStatus) => status === "done" || status === "failed";

// ジョブが終わるまで状態を取り直す間隔
export const POLL_INTERVAL_MS = 1000;
