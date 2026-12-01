import { FormEvent, useEffect, useState } from "react";
import { Board, createBoard, listBoards } from "./api";

export default function BoardList() {
  const [boards, setBoards] = useState<Board[]>([]);
  const [title, setTitle] = useState("");
  const [memo, setMemo] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    listBoards().then(setBoards, (e: Error) => setError(e.message));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    try {
      const board = await createBoard(title, memo);
      setBoards([board, ...boards]);
      setTitle("");
      setMemo("");
      setError("");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <form onSubmit={onSubmit} className="card">
        <h2>ボードを作成</h2>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="試合名（例：日本 vs ブラジル）" />
        <input value={memo} onChange={(e) => setMemo(e.target.value)} placeholder="試合情報メモ（任意）" />
        <button type="submit">作成</button>
        {error && <p className="error">{error}</p>}
      </form>
      <ul className="boards">
        {boards.map((b) => (
          <li key={b.id}>
            <a href={`#/boards/${b.id}`}>{b.title}</a>
            {b.memo && <span className="muted"> — {b.memo}</span>}
          </li>
        ))}
      </ul>
    </>
  );
}
