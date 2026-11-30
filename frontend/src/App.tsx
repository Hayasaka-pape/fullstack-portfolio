import { FormEvent, useEffect, useState } from "react";

type Resource = { id: number; name: string; description: string };
type Slot = { start_at: string; end_at: string };
type Reservation = Slot & { id: number; resource_id: number; status: "active" | "cancelled" };

const TOKEN_KEY = "booking_token";

async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY);
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    // トークン期限切れ等：ログイン画面に戻す
    localStorage.removeItem(TOKEN_KEY);
    location.reload();
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg: string }) => d.msg).join(" / ")
          : res.statusText;
    throw new Error(`${res.status}: ${message}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const fmt = (iso: string) => iso.slice(0, 16).replace("T", " ");
const hm = (iso: string) => iso.slice(11, 16);

function today(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export default function App() {
  const [loggedIn, setLoggedIn] = useState(() => localStorage.getItem(TOKEN_KEY) !== null);
  const [screen, setScreen] = useState<"resources" | "mine">("resources");

  if (!loggedIn) return <LoginScreen onLogin={() => setLoggedIn(true)} />;

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setLoggedIn(false);
  };
  return (
    <>
      <h1>Booking</h1>
      <nav>
        <button onClick={() => setScreen("resources")} disabled={screen === "resources"}>
          リソース一覧
        </button>
        <button onClick={() => setScreen("mine")} disabled={screen === "mine"}>
          自分の予約
        </button>
        <button onClick={logout}>ログアウト</button>
      </nav>
      {screen === "resources" ? <ResourcesScreen /> : <MyReservationsScreen />}
    </>
  );
}

function LoginScreen({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("/auth/register", "POST", { email, name, password });
      const { access_token } = await api<{ access_token: string }>("/auth/login", "POST", { email, password });
      localStorage.setItem(TOKEN_KEY, access_token);
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <h1>Booking — {mode === "login" ? "ログイン" : "ユーザー登録"}</h1>
      <form onSubmit={submit}>
        <input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required />
        {mode === "register" && (
          <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />
        )}
        <input
          type="password"
          placeholder="パスワード（8文字以上）"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
      </form>
      <button onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "アカウントを作成する" : "ログインに戻る"}
      </button>
      {error && <p className="error">{error}</p>}
    </>
  );
}

function ResourcesScreen() {
  const [resources, setResources] = useState<Resource[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [date, setDate] = useState(today());
  const [slots, setSlots] = useState<Slot[]>([]);
  const [start, setStart] = useState("10:00");
  const [end, setEnd] = useState("11:00");
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadResources = () => api<Resource[]>("/resources").then(setResources).catch((e) => setError(e.message));
  const loadSlots = () => {
    if (selected === null) return;
    api<Slot[]>(`/resources/${selected}/reservations?date=${date}`)
      .then(setSlots)
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    loadResources();
  }, []);
  useEffect(loadSlots, [selected, date]);

  async function createResource(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const r = await api<Resource>("/resources", "POST", { name: newName, description: newDesc });
      setNewName("");
      setNewDesc("");
      await loadResources();
      setSelected(r.id);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function reserve(e: FormEvent) {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await api("/reservations", "POST", { resource_id: selected, start_at: `${date}T${start}`, end_at: `${date}T${end}` });
      setMessage(`${date} ${start}〜${end} を予約しました`);
      loadSlots();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  const current = resources.find((r) => r.id === selected);
  return (
    <>
      <h2>リソース一覧</h2>
      <ul>
        {resources.map((r) => (
          <li key={r.id}>
            <button className={r.id === selected ? "selected" : ""} onClick={() => setSelected(r.id)}>
              {r.name}
            </button>{" "}
            {r.description}
          </li>
        ))}
      </ul>
      {resources.length === 0 && <p>リソースがまだありません。下のフォームから登録してください。</p>}

      <form onSubmit={createResource}>
        <input placeholder="リソース名（例：会議室A）" value={newName} onChange={(e) => setNewName(e.target.value)} required />
        <input placeholder="説明（任意）" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} />
        <button type="submit">リソースを登録</button>
      </form>

      {current && (
        <section>
          <h2>{current.name} の予約状況</h2>
          <label>
            日付 <input type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
          </label>
          <h3>予約済みの時間帯</h3>
          {slots.length === 0 ? (
            <p>この日の予約はありません（終日空き）</p>
          ) : (
            <ul>
              {slots.map((s) => (
                <li key={s.start_at}>
                  {s.start_at.slice(0, 10) === date ? hm(s.start_at) : fmt(s.start_at)} 〜{" "}
                  {s.end_at.slice(0, 10) === date ? hm(s.end_at) : fmt(s.end_at)}
                </li>
              ))}
            </ul>
          )}
          <form onSubmit={reserve}>
            <input type="time" value={start} onChange={(e) => setStart(e.target.value)} required />〜
            <input type="time" value={end} onChange={(e) => setEnd(e.target.value)} required />
            <button type="submit">この時間で予約</button>
          </form>
        </section>
      )}
      {message && <p>{message}</p>}
      {error && <p className="error">{error}</p>}
    </>
  );
}

function MyReservationsScreen() {
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [names, setNames] = useState<Record<number, string>>({});
  const [error, setError] = useState("");

  const load = () => {
    api<Reservation[]>("/reservations/mine").then(setReservations).catch((e) => setError(e.message));
  };
  useEffect(() => {
    load();
    api<Resource[]>("/resources")
      .then((rs) => setNames(Object.fromEntries(rs.map((r) => [r.id, r.name]))))
      .catch((e) => setError(e.message));
  }, []);

  async function cancel(id: number) {
    if (!confirm("この予約をキャンセルしますか？")) return;
    setError("");
    try {
      await api(`/reservations/${id}`, "DELETE");
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <h2>自分の予約</h2>
      {reservations.length === 0 && <p>予約はありません。</p>}
      <ul>
        {reservations.map((r) => (
          <li key={r.id}>
            {names[r.resource_id] ?? `リソース#${r.resource_id}`}：{fmt(r.start_at)} 〜 {fmt(r.end_at)}{" "}
            {r.status === "active" ? (
              <button onClick={() => cancel(r.id)}>キャンセル</button>
            ) : (
              <span>（キャンセル済み）</span>
            )}
          </li>
        ))}
      </ul>
      {error && <p className="error">{error}</p>}
    </>
  );
}
