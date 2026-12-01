// API の日時は UTC（タイムゾーン表記なし）で返る
export const formatDateTime = (value: string | null) =>
  value === null ? "—" : `${value.replace("T", " ").slice(0, 19)} UTC`;

export const formatNumber = (value: number | null) =>
  value === null ? "—" : value.toLocaleString("ja-JP", { maximumFractionDigits: 4 });
