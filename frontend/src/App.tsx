import { useEffect, useState, type FormEvent } from "react";
import { api, formatKickoff, getToken, setToken, type Match, type Team } from "./api";
import { MatchForm } from "./MatchForm";
import { Teams } from "./Teams";

type View = "upcoming" | "past" | "teams";

export function App() {
  const [loggedIn, setLoggedIn] = useState(getToken() !== null);
  if (!loggedIn) return <Auth onLogin={() => setLoggedIn(true)} />;
  return (
    <Main
      onLogout={() => {
        setToken(null);
        setLoggedIn(false);
      }}
    />
  );
}

function Auth({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("POST", "/auth/register", { email, name, password });
      const { access_token } = await api<{ access_token: string }>("POST", "/auth/login", {
        email,
        password,
      });
      setToken(access_token);
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <main>
      <h1>Matchday</h1>
      <p className="muted">応援チームの試合日程と観戦記録</p>
      <form onSubmit={submit}>
        <h2>{mode === "login" ? "ログイン" : "新規登録"}</h2>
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
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={mode === "register" ? 8 : undefined}
            required
          />
        </label>
        {error && <p className="error">{error}</p>}
        <button className="primary">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
        >
          {mode === "login" ? "アカウントを作成する" : "ログインに戻る"}
        </button>
      </form>
    </main>
  );
}

function Main({ onLogout }: { onLogout: () => void }) {
  const [view, setView] = useState<View>("upcoming");
  const [teams, setTeams] = useState<Team[]>([]);
  const [editing, setEditing] = useState<Match | "new" | null>(null);
  const [error, setError] = useState("");
  // 試合の登録・編集後に一覧を再取得させるためのカウンタ
  const [tick, setTick] = useState(0);

  const loadTeams = () =>
    api<Team[]>("GET", "/teams")
      .then(setTeams)
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    loadTeams();
  }, []);

  const tabs: [View, string][] = [
    ["upcoming", "今後の試合"],
    ["past", "観戦履歴"],
    ["teams", "チーム"],
  ];

  return (
    <main>
      <header>
        <h1>Matchday</h1>
        {tabs.map(([key, label]) => (
          <button
            key={key}
            className={view === key && editing === null ? "active" : ""}
            onClick={() => {
              setEditing(null);
              setView(key);
            }}
          >
            {label}
          </button>
        ))}
        <button className="primary" onClick={() => setEditing("new")}>
          ＋ 試合を登録
        </button>
        <button onClick={onLogout}>ログアウト</button>
      </header>
      {error && <p className="error">{error}</p>}
      {editing !== null ? (
        <MatchForm
          match={editing === "new" ? null : editing}
          teams={teams}
          onDone={() => {
            // 新規登録後は今後の試合一覧へ（チームタブから開いた場合も一覧に戻る）。
            // 編集の場合は開いていた一覧（今後／履歴）にそのまま戻る
            const wasNew = editing === "new";
            setEditing(null);
            setTick((t) => t + 1);
            if (wasNew) setView("upcoming");
          }}
        />
      ) : view === "teams" ? (
        <Teams teams={teams} reload={loadTeams} />
      ) : (
        <MatchList key={`${view}-${tick}`} when={view} teams={teams} onEdit={setEditing} />
      )}
    </main>
  );
}

function MatchList({
  when,
  teams,
  onEdit,
}: {
  when: "upcoming" | "past";
  teams: Team[];
  onEdit: (m: Match) => void;
}) {
  const [matches, setMatches] = useState<Match[]>([]);
  const [teamId, setTeamId] = useState("");
  const [error, setError] = useState("");
  const teamName = new Map(teams.map((t) => [t.id, t.name]));

  useEffect(() => {
    const query = new URLSearchParams({ when });
    if (teamId) query.set("team_id", teamId);
    api<Match[]>("GET", `/matches?${query}`)
      .then(setMatches)
      .catch((e: Error) => setError(e.message));
  }, [when, teamId]);

  async function remove(m: Match) {
    if (!confirm(`${m.opponent} 戦を削除しますか？`)) return;
    try {
      await api("DELETE", `/matches/${m.id}`);
      setMatches(matches.filter((x) => x.id !== m.id));
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section>
      <div className="row">
        <h2>{when === "upcoming" ? "今後の試合" : "観戦履歴"}</h2>
        <select value={teamId} onChange={(e) => setTeamId(e.target.value)}>
          <option value="">すべてのチーム</option>
          {teams.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
      </div>
      {error && <p className="error">{error}</p>}
      {matches.length === 0 ? (
        <p className="muted">試合はありません</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>キックオフ（JST）</th>
              <th>カード</th>
              <th>大会</th>
              <th>場所／配信</th>
              {when === "past" && <th>観戦記録</th>}
              <th></th>
            </tr>
          </thead>
          <tbody>
            {matches.map((m) => (
              <tr key={m.id}>
                <td>{formatKickoff(m.kickoff_at)}</td>
                <td>
                  {teamName.get(m.team_id)} vs {m.opponent}
                </td>
                <td>{m.competition}</td>
                <td>{m.venue}</td>
                {when === "past" && (
                  <td>
                    {m.home_score !== null && m.away_score !== null && (
                      <strong>
                        {m.home_score} - {m.away_score}{" "}
                      </strong>
                    )}
                    {m.watch_type ?? <span className="muted">未記録</span>}
                    {m.memo && <div>{m.memo}</div>}
                  </td>
                )}
                <td className="row">
                  <button onClick={() => onEdit(m)}>
                    {when === "past" ? "記録を編集" : "編集"}
                  </button>
                  <button onClick={() => remove(m)}>削除</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
