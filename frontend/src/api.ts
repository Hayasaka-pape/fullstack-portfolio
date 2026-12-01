export type Board = { id: number; title: string; memo: string; created_at: string };
export type Comment = { id: number; name: string; body: string; created_at: string };

export type ServerMessage =
  | { type: "history"; comments: Comment[] }
  | ({ type: "comment" } & Comment)
  | { type: "presence"; count: number }
  | { type: "error"; detail: string };

const API_URL: string = import.meta.env.VITE_API_URL ?? "/api";

function wsBaseUrl(): string {
  if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL;
  if (/^https?:\/\//.test(API_URL)) return API_URL.replace(/^http/, "ws").replace(/\/api\/?$/, "");
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  return `${protocol}://${location.hostname}:8000`;
}

export const boardSocketUrl = (id: number) => `${wsBaseUrl()}/ws/boards/${id}`;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    const { detail } = await res.json();
    throw new Error(typeof detail === "string" ? detail : "入力内容を確認してください");
  }
  return res.json();
}

export const listBoards = () => request<Board[]>("/boards");
export const getBoard = (id: number) => request<Board>(`/boards/${id}`);
export const createBoard = (title: string, memo: string) =>
  request<Board>("/boards", { method: "POST", body: JSON.stringify({ title, memo }) });
