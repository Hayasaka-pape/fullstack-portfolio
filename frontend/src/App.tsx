import { FormEvent, useEffect, useState } from "react";
import { api, getToken, setOnUnauthorized, setToken, thisMonth } from "./api";
import Categories from "./Categories";
import Expenses from "./Expenses";
import SummaryView from "./Summary";

type Screen = "expenses" | "summary" | "categories";

export default function App() {
  const [loggedIn, setLoggedIn] = useState(() => getToken() !== null);
  const [screen, setScreen] = useState<Screen>("expenses");
  const [month, setMonth] = useState(thisMonth); // 一覧とサマリで共有する

  const logout = () => {
    setToken(null);
    setLoggedIn(false);
  };
  useEffect(() => setOnUnauthorized(logout), []);

  if (!loggedIn) return <Login onLogin={() => setLoggedIn(true)} />;

  const tab = (s: Screen, label: string) => (
    <button className={screen === s ? "active" : ""} onClick={() => setScreen(s)}>
      {label}
    </button>
  );
  return (
    <>
      <nav>
        <strong>Expense</strong>
        {tab("expenses", "支出一覧")}
        {tab("summary", "月次サマリ")}
        {tab("categories", "カテゴリ管理")}
        <span className="spacer" />
        <button onClick={logout}>ログアウト</button>
      </nav>
      {screen === "expenses" && <Expenses month={month} setMonth={setMonth} />}
      {screen === "summary" && <SummaryView month={month} setMonth={setMonth} />}
      {screen === "categories" && <Categories />}
    </>
  );
}

function Login({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") {
        await api("/auth/register", { method: "POST", body: { email, name, password } });
      }
      const { access_token } = await api<{ access_token: string }>("/auth/login", {
        method: "POST",
        body: { email, password },
      });
      setToken(access_token);
      onLogin();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div>
      <h1>Expense</h1>
      <h2>{mode === "login" ? "ログイン" : "ユーザー登録"}</h2>
      <form onSubmit={submit} style={{ flexDirection: "column", alignItems: "flex-start" }}>
        <input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required />
        {mode === "register" && (
          <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />
        )}
        <input
          type="password"
          placeholder="パスワード（8文字以上）"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          minLength={mode === "register" ? 8 : undefined}
          required
        />
        <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
      </form>
      {error && <p className="error">{error}</p>}
      <button onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "アカウントを作成する" : "ログイン画面へ"}
      </button>
    </div>
  );
}
