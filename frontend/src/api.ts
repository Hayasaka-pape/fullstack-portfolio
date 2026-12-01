export type Team = { id: number; name: string; memo: string };

export const WATCH_TYPES = ["現地", "配信", "未観戦"] as const;
export type WatchType = (typeof WATCH_TYPES)[number];

export type Match = {
  id: number;
  team_id: number;
  opponent: string;
  kickoff_at: string; // サーバーは常に JST（+09:00）の ISO 8601 で返す
  competition: string;
  venue: string;
  watch_type: WatchType | null;
  home_score: number | null;
  away_score: number | null;
  memo: string;
};

const TOKEN_KEY = "matchday_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (token === null) localStorage.removeItem(TOKEN_KEY);
  else localStorage.setItem(TOKEN_KEY, token);
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    // トークン切れ：ログイン画面へ戻す
    setToken(null);
    location.reload();
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d: { msg: string }) => d.msg).join(" / ")
      : detail;
    throw new Error(message ?? `HTTP ${res.status}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const kickoffFormat = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatKickoff(iso: string): string {
  return kickoffFormat.format(new Date(iso));
}
