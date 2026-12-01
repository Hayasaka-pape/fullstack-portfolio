import { FormEvent, useCallback, useEffect, useState } from "react";
import { JobSummary, POLL_INTERVAL_MS, isFinished, listJobs, uploadCsv } from "./api";
import { formatDateTime } from "./format";
import StatusBadge from "./StatusBadge";

export default function JobListPage() {
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    listJobs()
      .then(setJobs)
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(load, [load]);

  // 未完了のジョブがある間だけ一覧を取り直す。
  // 通信エラーでも error の変化で effect が再実行され、再試行が続く。
  useEffect(() => {
    if (!jobs?.some((job) => !isFinished(job.status))) return;
    const timer = setTimeout(load, POLL_INTERVAL_MS);
    return () => clearTimeout(timer);
  }, [jobs, load, error]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const created = await uploadCsv(file);
      window.location.hash = `#/jobs/${created.id}`;
    } catch (err) {
      setError((err as Error).message);
      setUploading(false);
    }
  }

  return (
    <>
      <section className="card">
        <h2>CSV をアップロード</h2>
        <form onSubmit={handleSubmit} className="upload-form">
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <button type="submit" disabled={!file || uploading}>
            {uploading ? "送信中…" : "集計ジョブを作成"}
          </button>
        </form>
        <p className="hint">UTF-8 の CSV（1 行目はヘッダー）。集計はバックグラウンドで実行されます。</p>
        {error && <p className="error">{error}</p>}
      </section>

      <section className="card">
        <h2>ジョブ一覧</h2>
        {jobs === null ? (
          <p>読み込み中…</p>
        ) : jobs.length === 0 ? (
          <p>まだジョブがありません。</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>ファイル名</th>
                <th>状態</th>
                <th>作成日時</th>
                <th>完了日時</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    <a href={`#/jobs/${job.id}`}>#{job.id}</a>
                  </td>
                  <td>
                    <a href={`#/jobs/${job.id}`}>{job.filename}</a>
                  </td>
                  <td>
                    <StatusBadge status={job.status} />
                  </td>
                  <td>{formatDateTime(job.created_at)}</td>
                  <td>{formatDateTime(job.finished_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
