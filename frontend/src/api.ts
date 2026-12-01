export type League = { id: number; name: string }
export type Team = { id: number; league_id: number; name: string }
export type Match = {
  id: number
  league_id: number
  home_team_id: number
  away_team_id: number
  home_score: number
  away_score: number
  played_on: string
}
export type TableRow = {
  position: number
  team_id: number
  team_name: string
  played: number
  won: number
  drawn: number
  lost: number
  goals_for: number
  goals_against: number
  goal_diff: number
  points: number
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
    const data = await res.json().catch(() => ({}))
    const detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail ?? res.statusText)
    throw new Error(detail)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}
