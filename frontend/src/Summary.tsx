import { useEffect, useState } from "react";
import { api, Summary, yen } from "./api";
import { MonthPicker } from "./Expenses";

export default function SummaryView({ month, setMonth }: { month: string; setMonth: (m: string) => void }) {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    api<Summary>(`/summary?month=${month}`).then(setSummary, (err) => setError(err.message));
  }, [month]);

  const max = summary ? Math.max(1, ...summary.by_category.map((c) => c.total)) : 1;
  const prev = summary?.previous;

  return (
    <div>
      <h2>月次サマリ</h2>
      <MonthPicker month={month} setMonth={setMonth} />
      {error && <p className="error">{error}</p>}
      {summary && (
        <>
          <p style={{ fontSize: "1.4em" }}>
            合計 <strong>{yen(summary.total)}</strong>（{summary.count}件）
          </p>
          <p>
            前月比：
            {prev ? (
              <span className={prev.diff > 0 ? "up" : prev.diff < 0 ? "down" : ""}>
                {prev.diff >= 0 ? "+" : "-"}
                {yen(Math.abs(prev.diff))}（{prev.change_rate >= 0 ? "+" : ""}
                {prev.change_rate}%）／ {prev.month} の合計 {yen(prev.total)}
              </span>
            ) : (
              "前月のデータなし"
            )}
          </p>

          <h3>カテゴリ別</h3>
          {summary.by_category.length === 0 && <p>この月の支出はありません</p>}
          {summary.by_category.map((c) => (
            <div className="bar-row" key={c.category_id}>
              <span>{c.name}</span>
              <div className="bar" style={{ width: `${(c.total / max) * 100}%` }} />
              <span style={{ textAlign: "right" }}>
                {yen(c.total)}（{c.count}件）
              </span>
            </div>
          ))}
        </>
      )}
    </div>
  );
}
