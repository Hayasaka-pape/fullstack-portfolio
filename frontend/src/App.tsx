import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, clearToken, getToken, isoDate, setToken, type Habit, type MonthCalendar } from "./api";

type ErrorHandler = (e: unknown) => void;

function fetchMonth(habits: Habit[], month: string): Promise<MonthCalendar[]> {
  return Promise.all(habits.map((h) => api<MonthCalendar>(`/habits/${h.id}/calendar?month=${month}`)));
}

export default function App() {
  const [token, setTokenState] = useState(getToken());
  const [view, setView] = useState<"habits" | "calendar">("habits");
  const [error, setError] = useState("");

  const logout = useCallback(() => {
    clearToken();
    setTokenState(null);
  }, []);

  const onError = useCallback<ErrorHandler>(
    (e) => {
      if (e instanceof ApiError && e.status === 401) {
        logout();
        setError("ログインの有効期限が切れました。再度ログインしてください");
      } else {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [logout],
  );

  const onLogin = (t: string) => {
    setToken(t);
    setTokenState(t);
    setError("");
  };

  return (
    <main>
      <header>
        <h1>Habit</h1>
        {token && (
          <nav>
            <button className={view === "habits" ? "active" : ""} onClick={() => setView("habits")}>
              習慣一覧
            </button>
            <button className={view === "calendar" ? "active" : ""} onClick={() => setView("calendar")}>
              カレンダー
            </button>
            <button onClick={logout}>ログアウト</button>
          </nav>
        )}
      </header>
      {error && (
        <p className="error" role="alert">
          {error} <button onClick={() => setError("")}>閉じる</button>
        </p>
      )}
      {!token ? (
        <AuthForm onLogin={onLogin} onFail={setError} />
      ) : view === "habits" ? (
        <HabitsView onError={onError} />
      ) : (
        <CalendarView onError={onError} />
      )}
    </main>
  );
}

// ログイン失敗の 401 は「期限切れ」ではないので、共通の onError を通さずそのまま表示する
function AuthForm({ onLogin, onFail }: { onLogin: (token: string) => void; onFail: (message: string) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      if (mode === "register") await api("/auth/register", "POST", { email, name, password });
      const res = await api<{ access_token: string }>("/auth/login", "POST", { email, password });
      onLogin(res.access_token);
    } catch (err) {
      onFail(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <section className="card">
      <h2>{mode === "login" ? "ログイン" : "ユーザー登録"}</h2>
      <form onSubmit={submit}>
        <label htmlFor="auth-email">メールアドレス</label>
        <input id="auth-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        {mode === "register" && (
          <>
            <label htmlFor="auth-name">名前</label>
            <input id="auth-name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </>
        )}
        <label htmlFor="auth-password">パスワード</label>
        <input
          id="auth-password"
          type="password"
          required
          minLength={mode === "register" ? 8 : undefined}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
      </form>
      <button className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "アカウントをお持ちでない方はこちら（新規登録）" : "ログイン画面に戻る"}
      </button>
    </section>
  );
}

function HabitsView({ onError }: { onError: ErrorHandler }) {
  const [habits, setHabits] = useState<Habit[]>([]);
  const [checkedToday, setCheckedToday] = useState<Set<number>>(new Set());
  const [newName, setNewName] = useState("");
  const [newMemo, setNewMemo] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editMemo, setEditMemo] = useState("");

  const load = useCallback(async () => {
    try {
      const today = isoDate(new Date());
      const list = await api<Habit[]>("/habits");
      const cals = await fetchMonth(list, today.slice(0, 7));
      setHabits(list);
      setCheckedToday(new Set(list.filter((_, i) => cals[i].dates.includes(today)).map((h) => h.id)));
    } catch (e) {
      onError(e);
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action();
      await load();
    } catch (e) {
      onError(e);
    }
  };

  const toggleToday = (habit: Habit) => {
    const today = isoDate(new Date());
    return run(() =>
      checkedToday.has(habit.id)
        ? api(`/habits/${habit.id}/checkins/${today}`, "DELETE")
        : api(`/habits/${habit.id}/checkins`, "POST", { date: today }),
    );
  };

  const create = (e: FormEvent) => {
    e.preventDefault();
    return run(async () => {
      await api("/habits", "POST", { name: newName, memo: newMemo || null });
      setNewName("");
      setNewMemo("");
    });
  };

  const startEdit = (habit: Habit) => {
    setEditingId(habit.id);
    setEditName(habit.name);
    setEditMemo(habit.memo ?? "");
  };

  const saveEdit = (e: FormEvent) => {
    e.preventDefault();
    return run(async () => {
      await api(`/habits/${editingId}`, "PATCH", { name: editName, memo: editMemo || null });
      setEditingId(null);
    });
  };

  const remove = (habit: Habit) => {
    if (!confirm(`「${habit.name}」を削除しますか？チェック記録も消えます`)) return;
    return run(() => api(`/habits/${habit.id}`, "DELETE"));
  };

  return (
    <>
      <section className="card">
        <h2>習慣を追加</h2>
        <form onSubmit={create}>
          <label htmlFor="new-name">習慣の名前</label>
          <input id="new-name" required maxLength={100} value={newName} onChange={(e) => setNewName(e.target.value)} />
          <label htmlFor="new-memo">メモ（任意）</label>
          <input id="new-memo" value={newMemo} onChange={(e) => setNewMemo(e.target.value)} />
          <button type="submit">追加</button>
        </form>
      </section>

      <section className="card">
        <h2>習慣一覧</h2>
        {habits.length === 0 && <p>まだ習慣がありません。上のフォームから追加してください。</p>}
        <ul className="habits">
          {habits.map((h) =>
            editingId === h.id ? (
              <li key={h.id}>
                <form onSubmit={saveEdit}>
                  <label htmlFor="edit-name">名前を編集</label>
                  <input
                    id="edit-name"
                    required
                    maxLength={100}
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                  />
                  <label htmlFor="edit-memo">メモを編集</label>
                  <input id="edit-memo" value={editMemo} onChange={(e) => setEditMemo(e.target.value)} />
                  <button type="submit">保存</button>
                  <button type="button" onClick={() => setEditingId(null)}>
                    キャンセル
                  </button>
                </form>
              </li>
            ) : (
              <li key={h.id}>
                <button
                  className={checkedToday.has(h.id) ? "check done" : "check"}
                  aria-pressed={checkedToday.has(h.id)}
                  onClick={() => toggleToday(h)}
                >
                  {checkedToday.has(h.id) ? "✓ 今日済み" : "今日やった"}
                </button>
                <div className="habit-body">
                  <strong>{h.name}</strong>
                  {h.memo && <span className="memo">{h.memo}</span>}
                </div>
                <span className="streak">{h.current_streak}日連続</span>
                <button onClick={() => startEdit(h)}>編集</button>
                <button onClick={() => remove(h)}>削除</button>
              </li>
            ),
          )}
        </ul>
      </section>
    </>
  );
}

function CalendarView({ onError }: { onError: ErrorHandler }) {
  const now = new Date();
  const [cursor, setCursor] = useState({ year: now.getFullYear(), month: now.getMonth() + 1 });
  const [rows, setRows] = useState<{ habit: Habit; cal: MonthCalendar }[]>([]);

  const month = `${cursor.year}-${String(cursor.month).padStart(2, "0")}`;
  const daysInMonth = new Date(cursor.year, cursor.month, 0).getDate();
  const days = Array.from({ length: daysInMonth }, (_, i) => i + 1);
  const today = isoDate(now);
  const dayKey = (d: number) => `${month}-${String(d).padStart(2, "0")}`;

  useEffect(() => {
    (async () => {
      try {
        const list = await api<Habit[]>("/habits");
        const cals = await fetchMonth(list, month);
        setRows(list.map((habit, i) => ({ habit, cal: cals[i] })));
      } catch (e) {
        onError(e);
      }
    })();
  }, [month, onError]);

  const move = (delta: number) => {
    const d = new Date(cursor.year, cursor.month - 1 + delta, 1);
    setCursor({ year: d.getFullYear(), month: d.getMonth() + 1 });
  };

  return (
    <section className="card">
      <div className="month-nav">
        <button onClick={() => move(-1)}>← 前月</button>
        <h2>
          {cursor.year}年{cursor.month}月
        </h2>
        <button onClick={() => move(1)}>翌月 →</button>
      </div>
      {rows.length === 0 ? (
        <p>習慣がありません。</p>
      ) : (
        <div className="table-wrap">
          <table className="calendar">
            <thead>
              <tr>
                <th>習慣</th>
                {days.map((d) => (
                  <th key={d} className={dayKey(d) === today ? "today" : ""}>
                    {d}
                  </th>
                ))}
                <th>日数</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ habit, cal }) => (
                <tr key={habit.id}>
                  <th>{habit.name}</th>
                  {days.map((d) => (
                    <td key={d}>{cal.dates.includes(dayKey(d)) ? "○" : ""}</td>
                  ))}
                  <td>{cal.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
