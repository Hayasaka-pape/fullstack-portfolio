import { useEffect, useState, type FormEvent } from "react";

type Item = {
  id: string;
  url: string;
  title: string;
  note: string;
  tags: string[];
  is_read: boolean;
  created_at: string;
};

// FastAPI の detail は文字列（HTTPException）か配列（422 のバリデーションエラー）
function detailText(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((e) => e.msg).join(" / ");
  return "エラーが発生しました";
}

async function api<T>(path: string, token: string | null, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch("/api" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401 && token) {
    // トークン切れ：保存済みトークンを捨ててログイン画面へ戻す
    localStorage.removeItem("token");
    location.reload();
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(detailText(data.detail));
  return data as T;
}

export default function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("token"));
  // 画面遷移は state で切り替える：null = 一覧、"new" = 追加、Item = 編集
  const [editing, setEditing] = useState<Item | "new" | null>(null);

  if (!token) {
    return (
      <AuthView
        onLogin={(t) => {
          localStorage.setItem("token", t);
          setToken(t);
        }}
      />
    );
  }

  const logout = () => {
    localStorage.removeItem("token");
    setToken(null);
  };

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>Readlist</h1>
        <button onClick={logout}>ログアウト</button>
      </div>
      {editing === null ? (
        <ListView token={token} onAdd={() => setEditing("new")} onEdit={setEditing} />
      ) : (
        <ItemForm token={token} item={editing === "new" ? null : editing} onDone={() => setEditing(null)} />
      )}
    </>
  );
}

function AuthView({ onLogin }: { onLogin: (token: string) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("/auth/register", null, "POST", { email, name, password });
      const res = await api<{ access_token: string }>("/auth/login", null, "POST", { email, password });
      onLogin(res.access_token);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <form onSubmit={submit}>
      <h1>Readlist</h1>
      <h2>{mode === "login" ? "ログイン" : "ユーザー登録"}</h2>
      <label>
        メールアドレス
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      {mode === "register" && (
        <label>
          名前
          <input value={name} onChange={(e) => setName(e.target.value)} required />
        </label>
      )}
      <label>
        パスワード{mode === "register" && "（8文字以上）"}
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
        <button type="button" onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "新規登録はこちら" : "ログインに戻る"}
        </button>
      </div>
    </form>
  );
}

function ListView({ token, onAdd, onEdit }: { token: string; onAdd: () => void; onEdit: (item: Item) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [unread, setUnread] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let ignore = false; // 入力中に古いレスポンスが後から届いても上書きしない
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (tag) params.set("tag", tag);
    if (unread) params.set("unread", "true");
    api<Item[]>(`/items?${params}`, token)
      .then((data) => !ignore && setItems(data))
      .catch((err) => !ignore && setError(err.message));
    return () => {
      ignore = true;
    };
  }, [token, q, tag, unread, reload]);

  async function run(action: Promise<unknown>) {
    setError("");
    try {
      await action;
      setReload((n) => n + 1);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <div className="row">
        <input placeholder="タイトル・メモを検索" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="row" style={{ margin: 0 }}>
          <input type="checkbox" checked={unread} onChange={(e) => setUnread(e.target.checked)} />
          未読のみ
        </label>
        {tag && (
          <button className="tag" onClick={() => setTag("")}>
            #{tag} ✕
          </button>
        )}
        <button onClick={onAdd} style={{ marginLeft: "auto" }}>
          ＋ 追加
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {items.length === 0 && <p className="muted">アイテムがありません</p>}
      {items.map((item) => (
        <div key={item.id} className={item.is_read ? "item read" : "item"}>
          <div className="row">
            <input
              type="checkbox"
              title="読了"
              checked={item.is_read}
              onChange={() => run(api(`/items/${item.id}`, token, "PATCH", { is_read: !item.is_read }))}
            />
            <a className="title" href={item.url} target="_blank" rel="noreferrer">
              {item.title}
            </a>
          </div>
          {item.note && <p>{item.note}</p>}
          <div className="row">
            {item.tags.map((t) => (
              <button key={t} className="tag" onClick={() => setTag(t)}>
                #{t}
              </button>
            ))}
            <span className="muted">{new Date(item.created_at).toLocaleString("ja-JP")}</span>
            <button onClick={() => onEdit(item)}>編集</button>
            <button onClick={() => confirm(`「${item.title}」を削除しますか？`) && run(api(`/items/${item.id}`, token, "DELETE"))}>
              削除
            </button>
          </div>
        </div>
      ))}
    </>
  );
}

function ItemForm({ token, item, onDone }: { token: string; item: Item | null; onDone: () => void }) {
  const [url, setUrl] = useState(item?.url ?? "");
  const [title, setTitle] = useState(item?.title ?? "");
  const [note, setNote] = useState(item?.note ?? "");
  const [tags, setTags] = useState(item?.tags.join(", ") ?? "");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const body = { url, title, note, tags: tags.split(",") }; // 空白除去・空要素除去はサーバー側で行う
    try {
      if (item) await api(`/items/${item.id}`, token, "PATCH", body);
      else await api("/items", token, "POST", body);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <form onSubmit={submit}>
      <h2>{item ? "アイテムを編集" : "アイテムを追加"}</h2>
      <label>
        URL
        <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://..." required />
      </label>
      <label>
        タイトル
        <input value={title} onChange={(e) => setTitle(e.target.value)} required />
      </label>
      <label>
        メモ（任意）
        <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} />
      </label>
      <label>
        タグ（カンマ区切り）
        <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="python, db" />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button type="submit">保存</button>
        <button type="button" onClick={onDone}>
          キャンセル
        </button>
      </div>
    </form>
  );
}
