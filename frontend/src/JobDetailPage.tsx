import { useEffect, useState } from "react";
import { JobDetail, POLL_INTERVAL_MS, downloadUrl, getJob, isFinished } from "./api";
import { formatDateTime, formatNumber } from "./format";
import StatusBadge from "./StatusBadge";

export default function JobDetailPage({ id }: { id: number }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  // 終端状態（done / failed）になるまで状態を取り直す。
  // 一度の通信エラーで止まらないよう、error の変化でも取り直しを予約する。
  // job があるときのエラーは補足表示にとどめ、ポーリングを続ける。
  useEffect(() => {
    if (job && isFinished(job.status)) return;
    const timer = setTimeout(
      () =>
        getJob(id)
          .then((j) => {
            setJob(j);
            setError(null);
          })
          .catch((e: Error) => setError(e.message)),
      job ? POLL_INTERVAL_MS : 0,
    );
    return () => clearTimeout(timer);
  }, [id, job, error]);

  if (!job && error) return <p className="error">{error}</p>;
  if (!job) return <p>読み込み中…</p>;

  return (
    <>
      <section className="card">
        <h2>
          ジョブ #{job.id}：{job.filename}
        </h2>
        <dl className="meta">
          <dt>状態</dt>
          <dd>
            <StatusBadge status={job.status} />
          </dd>
          <dt>作成日時</dt>
          <dd>{formatDateTime(job.created_at)}</dd>
          <dt>完了日時</dt>
          <dd>{formatDateTime(job.finished_at)}</dd>
        </dl>
        {!isFinished(job.status) && <p className="hint">集計中です。完了すると自動で表示が更新されます。</p>}
        {error && <p className="error">更新に失敗しました：{error}（自動で再試行します）</p>}
        {job.error && <p className="error">{job.error}</p>}
      </section>

      {job.result && (
        <section className="card">
          <h2>集計結果（{job.result.rows.toLocaleString("ja-JP")} 行）</h2>
          <p>
            <a href={downloadUrl(job.id)}>結果を CSV でダウンロード</a>
          </p>
          <table>
            <thead>
              <tr>
                <th>列</th>
                <th>件数</th>
                <th>ユニーク数</th>
                <th>数値列</th>
                <th>合計</th>
                <th>平均</th>
                <th>最小</th>
                <th>最大</th>
              </tr>
            </thead>
            <tbody>
              {job.result.columns.map((col) => (
                <tr key={col.name}>
                  <td>{col.name}</td>
                  <td className="num">{formatNumber(col.count)}</td>
                  <td className="num">{formatNumber(col.unique)}</td>
                  <td>{col.numeric ? "○" : "—"}</td>
                  <td className="num">{formatNumber(col.sum)}</td>
                  <td className="num">{formatNumber(col.mean)}</td>
                  <td className="num">{formatNumber(col.min)}</td>
                  <td className="num">{formatNumber(col.max)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
