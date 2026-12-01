import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import BoardList from "./BoardList";
import BoardView from "./BoardView";
import "./styles.css";

function boardIdFromHash(): number | null {
  const match = location.hash.match(/^#\/boards\/(\d+)$/);
  return match ? Number(match[1]) : null;
}

function App() {
  const [boardId, setBoardId] = useState(boardIdFromHash);

  useEffect(() => {
    const onHashChange = () => setBoardId(boardIdFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return (
    <main>
      <h1>
        <a href="#/">Live Board</a>
      </h1>
      {boardId === null ? <BoardList /> : <BoardView key={boardId} id={boardId} />}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
