import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  api, currentUserId, getToken, setOnUnauthorized, setToken,
  Comment, Priority, Project, ProjectDetail, Status, Task, TaskPage, User,
} from "./api";

// No router: the current screen is plain state.
type View =
  | { name: "login" }
  | { name: "projects" }
  | { name: "project"; projectId: number }
  | { name: "task"; projectId: number; taskId: number };

const STATUSES: Status[] = ["todo", "doing", "done"];
const PRIORITIES: Priority[] = ["low", "medium", "high"];
const PAGE_SIZE = 10;

const errMsg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function App() {
  const [view, setView] = useState<View>(getToken() ? { name: "projects" } : { name: "login" });

  useEffect(() => setOnUnauthorized(() => setView({ name: "login" })), []);

  const logout = () => {
    setToken(null);
    setView({ name: "login" });
  };

  return (
    <div className="container">
      <header>
        <h1>TaskBoard</h1>
        {view.name !== "login" && <button onClick={logout}>ログアウト</button>}
      </header>
      {view.name === "login" && <LoginScreen onDone={() => setView({ name: "projects" })} />}
      {view.name === "projects" && (
        <ProjectsScreen onOpen={(projectId) => setView({ name: "project", projectId })} />
      )}
      {view.name === "project" && (
        <ProjectScreen
          projectId={view.projectId}
          onBack={() => setView({ name: "projects" })}
          onOpenTask={(taskId) => setView({ name: "task", projectId: view.projectId, taskId })}
        />
      )}
      {view.name === "task" && (
        <TaskScreen
          projectId={view.projectId}
          taskId={view.taskId}
          onBack={() => setView({ name: "project", projectId: view.projectId })}
        />
      )}
    </div>
  );
}

// ---------- 1. Login / Register ----------

function LoginScreen({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("POST", "/auth/register", { email, name, password });
      const { access_token } = await api<{ access_token: string }>("POST", "/auth/login", { email, password });
      setToken(access_token);
      onDone();
    } catch (err) {
      setError(errMsg(err));
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h2>{mode === "login" ? "ログイン" : "ユーザー登録"}</h2>
      <input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required />
      {mode === "register" && (
        <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />
      )}
      <input
        type="password"
        placeholder={mode === "register" ? "パスワード（8文字以上）" : "パスワード"}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
      />
      {error && <p className="error">{error}</p>}
      <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>
      <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "アカウントを作成する" : "ログインに戻る"}
      </button>
    </form>
  );
}

// ---------- 2. Project list ----------

function ProjectsScreen({ onOpen }: { onOpen: (id: number) => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Project[]>("GET", "/projects").then(setProjects, (e) => setError(errMsg(e)));
  }, []);
  useEffect(load, [load]);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api("POST", "/projects", { name, description });
      setName("");
      setDescription("");
      load();
    } catch (err) {
      setError(errMsg(err));
    }
  };

  return (
    <>
      <h2>プロジェクト一覧</h2>
      {error && <p className="error">{error}</p>}
      <ul className="list">
        {projects.map((p) => (
          <li key={p.id} onClick={() => onOpen(p.id)}>
            <strong>{p.name}</strong> <span className="muted">{p.description}</span>
          </li>
        ))}
        {projects.length === 0 && <li className="muted">プロジェクトはまだありません</li>}
      </ul>
      <form className="card" onSubmit={create}>
        <h3>新規プロジェクト</h3>
        <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />
        <input placeholder="説明（任意）" value={description} onChange={(e) => setDescription(e.target.value)} />
        <button type="submit">作成</button>
      </form>
    </>
  );
}

// ---------- 3. Project detail (task list + filter + create) ----------

function ProjectScreen({ projectId, onBack, onOpenTask }: {
  projectId: number; onBack: () => void; onOpenTask: (id: number) => void;
}) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [page, setPage] = useState<TaskPage>({ items: [], total: 0 });
  const [status, setStatus] = useState("");
  const [assignee, setAssignee] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<Priority>("medium");
  const [newAssignee, setNewAssignee] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [memberEmail, setMemberEmail] = useState("");

  const loadProject = useCallback(() => {
    api<ProjectDetail>("GET", `/projects/${projectId}`).then(setProject, (e) => setError(errMsg(e)));
  }, [projectId]);

  const loadTasks = useCallback(() => {
    const q = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (status) q.set("status", status);
    if (assignee) q.set("assignee_id", assignee);
    api<TaskPage>("GET", `/projects/${projectId}/tasks?${q}`).then(setPage, (e) => setError(errMsg(e)));
  }, [projectId, status, assignee, offset]);

  useEffect(loadProject, [loadProject]);
  useEffect(loadTasks, [loadTasks]);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(errMsg(err));
    }
  };

  const createTask = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api("POST", `/projects/${projectId}/tasks`, {
        title, description, priority,
        assignee_id: newAssignee ? Number(newAssignee) : null,
        due_date: dueDate || null,
      });
      setTitle(""); setDescription(""); setPriority("medium"); setNewAssignee(""); setDueDate("");
      loadTasks();
    });
  };

  const addMember = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api("POST", `/projects/${projectId}/members`, { email: memberEmail });
      setMemberEmail("");
      loadProject();
    });
  };

  const deleteProject = () => {
    if (!confirm("このプロジェクトを削除しますか？（タスク・コメントも削除されます）")) return;
    run(async () => {
      await api("DELETE", `/projects/${projectId}`);
      onBack();
    });
  };

  if (!project) {
    return (
      <>
        <button onClick={onBack}>← 一覧へ</button>
        {error && <p className="error">{error}</p>}
      </>
    );
  }

  const isOwner = project.owner_id === currentUserId();
  const memberName = (id: number | null) => project.members.find((m) => m.id === id)?.name ?? "未割当";

  return (
    <>
      <button onClick={onBack}>← 一覧へ</button>
      <h2>{project.name}</h2>
      <p className="muted">{project.description}</p>
      {error && <p className="error">{error}</p>}

      <section className="card">
        <h3>メンバー</h3>
        <p>{project.members.map((m) => `${m.name}（${m.email}）`).join("、")}</p>
        {isOwner && (
          <form className="row" onSubmit={addMember}>
            <input type="email" placeholder="追加するメールアドレス" value={memberEmail}
              onChange={(e) => setMemberEmail(e.target.value)} required />
            <button type="submit">追加</button>
          </form>
        )}
      </section>

      <h3>タスク（{page.total}件）</h3>
      <div className="row">
        <select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
          <option value="">全ステータス</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={assignee} onChange={(e) => { setAssignee(e.target.value); setOffset(0); }}>
          <option value="">全担当者</option>
          {project.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      </div>
      <table>
        <thead>
          <tr><th>タイトル</th><th>ステータス</th><th>優先度</th><th>担当者</th><th>期限</th></tr>
        </thead>
        <tbody>
          {page.items.map((t) => (
            <tr key={t.id} onClick={() => onOpenTask(t.id)}>
              <td>{t.title}</td>
              <td><span className={`badge ${t.status}`}>{t.status}</span></td>
              <td>{t.priority}</td>
              <td>{memberName(t.assignee_id)}</td>
              <td>{t.due_date ?? "-"}</td>
            </tr>
          ))}
          {page.items.length === 0 && <tr><td colSpan={5} className="muted">タスクはありません</td></tr>}
        </tbody>
      </table>
      <div className="row">
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>前へ</button>
        <span className="muted">
          {page.total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} / {page.total}
        </span>
        <button disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>次へ</button>
      </div>

      <form className="card" onSubmit={createTask}>
        <h3>新規タスク</h3>
        <input placeholder="タイトル" value={title} onChange={(e) => setTitle(e.target.value)} required />
        <textarea placeholder="説明（任意）" value={description} onChange={(e) => setDescription(e.target.value)} />
        <div className="row">
          <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
            {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
          <select value={newAssignee} onChange={(e) => setNewAssignee(e.target.value)}>
            <option value="">未割当</option>
            {project.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
          <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
        </div>
        <button type="submit">作成</button>
      </form>

      {isOwner && <button className="danger" onClick={deleteProject}>プロジェクトを削除</button>}
    </>
  );
}

// ---------- 4. Task detail (edit + comments) ----------

function TaskScreen({ projectId, taskId, onBack }: { projectId: number; taskId: number; onBack: () => void }) {
  const [task, setTask] = useState<Task | null>(null);
  const [members, setMembers] = useState<User[]>([]);
  const [comments, setComments] = useState<Comment[]>([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const loadComments = useCallback(() => {
    api<Comment[]>("GET", `/tasks/${taskId}/comments`).then(setComments, (e) => setError(errMsg(e)));
  }, [taskId]);

  useEffect(() => {
    api<Task>("GET", `/tasks/${taskId}`).then(setTask, (e) => setError(errMsg(e)));
    api<ProjectDetail>("GET", `/projects/${projectId}`).then((p) => setMembers(p.members), (e) => setError(errMsg(e)));
    loadComments();
  }, [taskId, projectId, loadComments]);

  if (!task) {
    return (
      <>
        <button onClick={onBack}>← プロジェクトへ</button>
        {error && <p className="error">{error}</p>}
      </>
    );
  }

  const edit = (patch: Partial<Task>) => {
    setTask({ ...task, ...patch });
    setSaved(false);
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const { title, description, status, priority, assignee_id, due_date } = task;
      setTask(await api<Task>("PATCH", `/tasks/${taskId}`, { title, description, status, priority, assignee_id, due_date }));
      setSaved(true);
    } catch (err) {
      setError(errMsg(err));
    }
  };

  const remove = async () => {
    if (!confirm("このタスクを削除しますか？")) return;
    try {
      await api("DELETE", `/tasks/${taskId}`);
      onBack();
    } catch (err) {
      setError(errMsg(err));
    }
  };

  const postComment = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api("POST", `/tasks/${taskId}/comments`, { body });
      setBody("");
      loadComments();
    } catch (err) {
      setError(errMsg(err));
    }
  };

  const authorName = (id: number) => members.find((m) => m.id === id)?.name ?? `#${id}`;

  return (
    <>
      <button onClick={onBack}>← プロジェクトへ</button>
      {error && <p className="error">{error}</p>}

      <form className="card" onSubmit={save}>
        <h2>タスク #{task.id}</h2>
        <label>タイトル<input value={task.title} onChange={(e) => edit({ title: e.target.value })} required /></label>
        <label>説明<textarea value={task.description} onChange={(e) => edit({ description: e.target.value })} /></label>
        <div className="row">
          <label>ステータス
            <select value={task.status} onChange={(e) => edit({ status: e.target.value as Status })}>
              {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label>優先度
            <select value={task.priority} onChange={(e) => edit({ priority: e.target.value as Priority })}>
              {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
          <label>担当者
            <select value={task.assignee_id ?? ""}
              onChange={(e) => edit({ assignee_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">未割当</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </label>
          <label>期限
            <input type="date" value={task.due_date ?? ""} onChange={(e) => edit({ due_date: e.target.value || null })} />
          </label>
        </div>
        <div className="row">
          <button type="submit">保存</button>
          {saved && <span className="muted">保存しました</span>}
          <button type="button" className="danger" onClick={remove}>削除</button>
        </div>
      </form>

      <section className="card">
        <h3>コメント</h3>
        <ul className="comments">
          {comments.map((c) => (
            <li key={c.id}>
              <span className="muted">{authorName(c.author_id)}・{new Date(c.created_at).toLocaleString()}</span>
              <p>{c.body}</p>
            </li>
          ))}
          {comments.length === 0 && <li className="muted">コメントはまだありません</li>}
        </ul>
        <form onSubmit={postComment}>
          <textarea placeholder="コメントを書く" value={body} onChange={(e) => setBody(e.target.value)} required />
          <button type="submit">投稿</button>
        </form>
      </section>
    </>
  );
}
