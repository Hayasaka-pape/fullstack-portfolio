export const AREA_LABEL = {
  career: 'キャリア',
  sidejob: '副業',
  learning: '学習',
  investment: '投資',
  life: '生活',
  other: 'その他',
} as const
export const STATUS_LABEL = { active: '進行中', waiting: '待ち', on_hold: '保留', done: '完了' } as const
export const PRIORITY_LABEL = { high: '高', medium: '中', low: '低' } as const

export type Area = keyof typeof AREA_LABEL
export type Status = keyof typeof STATUS_LABEL
export type Priority = keyof typeof PRIORITY_LABEL

export type Initiative = {
  id: number
  title: string
  area: Area
  status: Status
  priority: Priority
  next_action: string | null
  next_action_due: string | null
  review_on: string | null
  created_at: string
  updated_at: string
}

export type Log = { id: number; body: string; created_at: string }

export type Dashboard = {
  today: string
  status_counts: Record<Status, number>
  area_counts: Record<Area, number>
  overdue_actions: Initiative[]
  overdue_reviews: Initiative[]
  recent: Initiative[]
}

export const fmtDateTime = (s: string) => {
  // サーバーはタイムゾーン無しの UTC 時刻を返すため、日本時間で表示する
  //（APP_TZ の既定 Asia/Tokyo と同じ）。'Z' を付けて UTC として解釈する
  const d = new Date(s.endsWith('Z') ? s : `${s}Z`)
  return d.toLocaleString('ja-JP', {
    timeZone: 'Asia/Tokyo',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const token = localStorage.getItem('token')
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401 && token) {
    // トークン期限切れ等。ログイン画面に戻す
    localStorage.removeItem('token')
    location.reload()
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    const msg = Array.isArray(detail)
      ? detail.map((d: { loc: unknown[]; msg: string }) => `${d.loc.slice(1).join('.')}: ${d.msg}`).join('\n')
      : detail
    throw new Error(msg || `${res.status} ${res.statusText}`)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}
