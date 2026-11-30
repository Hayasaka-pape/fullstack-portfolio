export type Product = {
  id: number;
  name: string;
  description: string;
  price: number;
  stock: number;
};
export type Cart = {
  items: { product_id: number; name: string; price: number; quantity: number; subtotal: number }[];
  total: number;
};
export type Order = {
  id: number;
  status: "pending" | "shipped" | "completed";
  total_amount: number;
  created_at: string;
  items: { product_id: number; product_name: string; quantity: number; unit_price: number; subtotal: number }[];
};

// FastAPI の detail は文字列（HTTPException）か配列（バリデーションエラー）
function formatDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join(" / ");
  return null;
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const token = localStorage.getItem("token");
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(formatDetail(data?.detail) ?? `HTTP ${res.status}`);
  return data as T;
}

export const yen = (n: number) => `¥${n.toLocaleString()}`;
