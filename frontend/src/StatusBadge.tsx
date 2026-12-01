import type { JobStatus } from "./api";

const LABELS: Record<JobStatus, string> = {
  pending: "待機中",
  running: "集計中",
  done: "完了",
  failed: "失敗",
};

export default function StatusBadge({ status }: { status: JobStatus }) {
  return <span className={`badge badge-${status}`}>{LABELS[status]}</span>;
}
