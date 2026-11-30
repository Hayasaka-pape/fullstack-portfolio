import { FormEvent, useEffect, useState } from "react";

type Status = "applied" | "screening" | "interview" | "result";
type Outcome = "offer" | "rejected" | "withdrawn";

type Application = {
  id: number;
  company: string;
  role: string;
  source: string;
  status: Status;
  outcome: Outcome | null;
  interview_at: string | null;
  applied_on: string;
  memo: string;
  updated_at: string;
};

const STATUS_LABEL: Record<Status, string> = {
  applied: "応募済",
  screening: "書類選考",
  interview: "面接",
  result: "結果",
};
const OUTCOME_LABEL: Record<Outcome, string> = { offer: "内定", rejected: "不採用", withdrawn: "辞退" };
const STATUSES = Object.keys(STATUS_LABEL) as Status[];

class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function api<T>(path: string, token: string | null, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // FastAPI の detail は文字列、または 422 時は {msg, loc}[] の配列
    const d = data.detail;
    const msg = Array.isArray(d) ? d.map((e: { loc: string[]; msg: string }) => `${e.loc[e.loc.length - 1]}: ${e.msg}`).join(" / ") : d;
    throw new ApiError(res.status, msg || `エラー (${res.status})`);
  }
  return data as T;
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("token"));
  // 画面遷移は state で切り替える：null=一覧、"new"=新規、Application=編集
  const [editing, setEditing] = useState<Application | "new" | null>(null);

  const saveToken = (t: string | null) => {
    if (t) localStorage.setItem("token", t);
    else localStorage.removeItem("token");
    setToken(t);
  };

  if (!token) return <AuthScreen onLogin={saveToken} />;

  const onError = (e: unknown) => {
    if (e instanceof ApiError && e.status === 401) saveToken(null);
    return e instanceof Error ? e.message : String(e);
  };

  return (
    <div style={{ maxWidth: 860, margin: "0 auto", padding: 16, fontFamily: "sans-serif" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>Job Tracker</h1>
        <button onClick={() => saveToken(null)}>ログアウト</button>
      </header>
      {editing === null ? (
        <ListScreen token={token} onError={onError} onNew={() => setEditing("new")} onEdit={setEditing} />
      ) : (
        <FormScreen
          token={token}
          onError={onError}
          item={editing === "new" ? null : editing}
          onDone={() => setEditing(null)}
        />
      )}
    </div>
  );
}

function AuthScreen({ onLogin }: { onLogin: (token: string) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("/auth/register", null, "POST", { email, name, password });
      const res = await api<{ access_token: string }>("/auth/login", null, "POST", { email, password });
      onLogin(res.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <form onSubmit={submit} style={{ maxWidth: 360, margin: "64px auto", display: "grid", gap: 8, fontFamily: "sans-serif" }}>
      <h1>Job Tracker {mode === "login" ? "ログイン" : "新規登録"}</h1>
      <input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required />
      {mode === "register" && <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />}
      <input
        type="password"
        placeholder={mode === "register" ? "パスワード（8文字以上）" : "パスワード"}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
      />
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
      <button type="button" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "アカウントを作成する" : "ログインに戻る"}
      </button>
    </form>
  );
}

type ScreenProps = { token: string; onError: (e: unknown) => string };

function ListScreen({ token, onError, onNew, onEdit }: ScreenProps & { onNew: () => void; onEdit: (a: Application) => void }) {
  const [filter, setFilter] = useState<Status | "">("");
  const [items, setItems] = useState<Application[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    api<Application[]>(filter ? `/applications?status=${filter}` : "/applications", token)
      .then(setItems)
      .catch((e) => setError(onError(e)));
  }, [filter, token]);

  return (
    <>
      <nav style={{ display: "flex", gap: 4, marginBottom: 12 }}>
        {(["", ...STATUSES] as const).map((s) => (
          <button key={s} onClick={() => setFilter(s)} style={{ fontWeight: filter === s ? "bold" : "normal" }}>
            {s ? STATUS_LABEL[s] : "すべて"}
          </button>
        ))}
        <button onClick={onNew} style={{ marginLeft: "auto" }}>
          ＋ 応募を登録
        </button>
      </nav>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      {items.length === 0 ? (
        <p>応募はまだありません。</p>
      ) : (
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ textAlign: "left" }}>
              <th>会社名</th>
              <th>職種</th>
              <th>媒体</th>
              <th>ステータス</th>
              <th>面接日時</th>
              <th>応募日</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id} onClick={() => onEdit(a)} style={{ cursor: "pointer", borderTop: "1px solid #ddd" }}>
                <td>{a.company}</td>
                <td>{a.role}</td>
                <td>{a.source}</td>
                <td>
                  {STATUS_LABEL[a.status]}
                  {a.outcome && `（${OUTCOME_LABEL[a.outcome]}）`}
                </td>
                <td>{a.interview_at?.slice(0, 16).replace("T", " ") ?? "-"}</td>
                <td>{a.applied_on}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function FormScreen({ token, onError, item, onDone }: ScreenProps & { item: Application | null; onDone: () => void }) {
  const [form, setForm] = useState({
    company: item?.company ?? "",
    role: item?.role ?? "",
    source: item?.source ?? "",
    status: item?.status ?? ("applied" as Status),
    outcome: item?.outcome ?? "",
    interview_at: item?.interview_at?.slice(0, 16) ?? "",
    applied_on: item?.applied_on ?? new Date().toLocaleDateString("sv-SE"), // sv-SE は YYYY-MM-DD 形式
    memo: item?.memo ?? "",
  });
  const [error, setError] = useState("");
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = {
      ...form,
      outcome: form.status === "result" && form.outcome ? form.outcome : null,
      interview_at: form.interview_at || null,
    };
    try {
      if (item) await api(`/applications/${item.id}`, token, "PATCH", body);
      else await api("/applications", token, "POST", body);
      onDone();
    } catch (err) {
      setError(onError(err));
    }
  };

  const remove = async () => {
    if (!item || !confirm(`「${item.company}」の応募を削除しますか？`)) return;
    try {
      await api(`/applications/${item.id}`, token, "DELETE");
      onDone();
    } catch (err) {
      setError(onError(err));
    }
  };

  return (
    <form onSubmit={submit} style={{ display: "grid", gap: 8, maxWidth: 480 }}>
      <h2>{item ? "応募を編集" : "応募を登録"}</h2>
      <label>
        会社名 <input value={form.company} onChange={set("company")} required />
      </label>
      <label>
        職種 <input value={form.role} onChange={set("role")} required />
      </label>
      <label>
        媒体 <input value={form.source} onChange={set("source")} placeholder="Indeed / BizReach / 直接応募" required />
      </label>
      <label>
        ステータス{" "}
        <select value={form.status} onChange={set("status")}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABEL[s]}
            </option>
          ))}
        </select>
      </label>
      {form.status === "result" && (
        <label>
          結果{" "}
          <select value={form.outcome} onChange={set("outcome")}>
            <option value="">未記入</option>
            {(Object.keys(OUTCOME_LABEL) as Outcome[]).map((o) => (
              <option key={o} value={o}>
                {OUTCOME_LABEL[o]}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        面接日時 <input type="datetime-local" value={form.interview_at} onChange={set("interview_at")} />
      </label>
      <label>
        応募日 <input type="date" value={form.applied_on} onChange={set("applied_on")} required />
      </label>
      <label>
        メモ <textarea value={form.memo} onChange={set("memo")} rows={4} style={{ width: "100%" }} />
      </label>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button type="submit">保存</button>
        <button type="button" onClick={onDone}>
          キャンセル
        </button>
        {item && (
          <button type="button" onClick={remove} style={{ marginLeft: "auto", color: "crimson" }}>
            削除
          </button>
        )}
      </div>
    </form>
  );
}
