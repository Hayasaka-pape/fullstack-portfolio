export type Category = { id: number; name: string };
export type Expense = { id: number; amount: number; date: string; category_id: number; memo: string | null };
export type Summary = {
  month: string;
  total: number;
  count: number;
  by_category: { category_id: number; name: string; total: number; count: number }[];
  previous: { month: string; total: number; diff: number; change_rate: number } | null;
};

const TOKEN_KEY = "expense_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

// トークン切れ等で 401 を受けたら App 側でログイン画面に戻す
let onUnauthorized = () => {};
export const setOnUnauthorized = (fn: () => void) => {
  onUnauthorized = fn;
};

function errorMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join(", ");
  return "エラーが発生しました";
}

type Options = { method?: string; body?: unknown };

export async function request(path: string, options: Options = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  if (res.status === 401 && token) onUnauthorized();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(errorMessage(data.detail));
  }
  return res;
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const res = await request(path, options);
  return (res.status === 204 ? undefined : await res.json()) as T;
}

// 月は "YYYY-MM"。ローカル時刻基準で扱う
export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function thisMonth(): string {
  const d = new Date();
  return shiftMonth(`${d.getFullYear()}-${d.getMonth() + 1}`, 0);
}

export const yen = (n: number) => `¥${n.toLocaleString()}`;
