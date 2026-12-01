import { useState, type FormEvent } from "react";
import { api, type Team } from "./api";

export function Teams({ teams, reload }: { teams: Team[]; reload: () => Promise<void> }) {
  const [name, setName] = useState("");
  const [memo, setMemo] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editMemo, setEditMemo] = useState("");
  const [error, setError] = useState("");

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      await reload();
      return true;
    } catch (err) {
      setError((err as Error).message);
      return false;
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault();
    if (await run(() => api("POST", "/teams", { name, memo }))) {
      setName("");
      setMemo("");
    }
  }

  async function save(id: number) {
    if (await run(() => api("PATCH", `/teams/${id}`, { name: editName, memo: editMemo }))) {
      setEditingId(null);
    }
  }

  function startEdit(t: Team) {
    setEditingId(t.id);
    setEditName(t.name);
    setEditMemo(t.memo);
  }

  function remove(t: Team) {
    if (confirm(`${t.name} を削除しますか？`)) run(() => api("DELETE", `/teams/${t.id}`));
  }

  return (
    <section>
      <h2>応援チーム</h2>
      <form onSubmit={add} className="row">
        <input placeholder="チーム名" value={name} onChange={(e) => setName(e.target.value)} required />
        <input placeholder="メモ（任意）" value={memo} onChange={(e) => setMemo(e.target.value)} />
        <button className="primary">追加</button>
      </form>
      {error && <p className="error">{error}</p>}
      <table>
        <tbody>
          {teams.map((t) =>
            editingId === t.id ? (
              <tr key={t.id}>
                <td>
                  <input value={editName} onChange={(e) => setEditName(e.target.value)} />
                </td>
                <td>
                  <input value={editMemo} onChange={(e) => setEditMemo(e.target.value)} />
                </td>
                <td className="row">
                  <button className="primary" onClick={() => save(t.id)}>
                    保存
                  </button>
                  <button onClick={() => setEditingId(null)}>キャンセル</button>
                </td>
              </tr>
            ) : (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td className="muted">{t.memo}</td>
                <td className="row">
                  <button onClick={() => startEdit(t)}>編集</button>
                  <button onClick={() => remove(t)}>削除</button>
                </td>
              </tr>
            ),
          )}
        </tbody>
      </table>
    </section>
  );
}
