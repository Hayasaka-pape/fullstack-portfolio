import { FormEvent, useEffect, useRef, useState } from "react";
import { Board, Comment, ServerMessage, boardSocketUrl, getBoard } from "./api";

type Status = "接続中…" | "接続済み" | "切断" | "ボードが見つかりません";

export default function BoardView({ id }: { id: number }) {
  const [board, setBoard] = useState<Board | null>(null);
  const [comments, setComments] = useState<Comment[]>([]);
  const [count, setCount] = useState(0);
  const [status, setStatus] = useState<Status>("接続中…");
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [body, setBody] = useState("");
  const [attempt, setAttempt] = useState(0);
  const socket = useRef<WebSocket | null>(null);

  useEffect(() => {
    getBoard(id).then(setBoard, (e: Error) => setError(e.message));
  }, [id]);

  useEffect(() => {
    const ws = new WebSocket(boardSocketUrl(id));
    socket.current = ws;
    setStatus("接続中…");
    ws.onopen = () => setStatus("接続済み");
    ws.onclose = (e) => setStatus(e.code === 4404 ? "ボードが見つかりません" : "切断");
    ws.onmessage = (e) => {
      const msg: ServerMessage = JSON.parse(e.data);
      if (msg.type === "history") setComments(msg.comments);
      // 接続直後は履歴と配信が重なりうるため id で重複を除く
      else if (msg.type === "comment")
        setComments((prev) => (prev.some((c) => c.id === msg.id) ? prev : [...prev, msg]));
      else if (msg.type === "presence") setCount(msg.count);
      else setError(msg.detail);
    };
    return () => {
      ws.onclose = null;
      ws.close();
    };
  }, [id, attempt]);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    socket.current?.send(JSON.stringify({ type: "comment", name, body }));
    setBody("");
    setError("");
  }

  return (
    <>
      <h2>{board?.title ?? `ボード #${id}`}</h2>
      {board?.memo && <p className="muted">{board.memo}</p>}
      <p className="status">
        <span className={status === "接続済み" ? "online" : "offline"}>● {status}</span>
        {status === "接続済み" && <span> / 接続中 {count} 人</span>}
        {status === "切断" && (
          <button type="button" onClick={() => setAttempt(attempt + 1)}>
            再接続
          </button>
        )}
      </p>
      <ol className="comments">
        {comments.map((c) => (
          <li key={c.id}>
            <strong>{c.name}</strong>
            <time>{new Date(c.created_at).toLocaleTimeString()}</time>
            <p>{c.body}</p>
          </li>
        ))}
      </ol>
      <form onSubmit={onSubmit} className="card">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="表示名（空なら名無し）" />
        <input value={body} onChange={(e) => setBody(e.target.value)} placeholder="実況コメント" />
        <button type="submit" disabled={status !== "接続済み"}>
          投稿
        </button>
        {error && <p className="error">{error}</p>}
      </form>
    </>
  );
}
