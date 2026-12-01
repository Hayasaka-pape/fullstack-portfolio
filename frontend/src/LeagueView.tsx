import { useEffect, useState, type FormEvent } from 'react'
import { api, type League, type Match, type TableRow, type Team } from './api'

const today = () => new Date().toISOString().slice(0, 10)

export default function LeagueView({ league }: { league: League }) {
  const [teams, setTeams] = useState<Team[]>([])
  const [matches, setMatches] = useState<Match[]>([])
  const [table, setTable] = useState<TableRow[]>([])
  const [teamName, setTeamName] = useState('')
  const [form, setForm] = useState({ home: '', away: '', homeScore: '0', awayScore: '0', playedOn: today() })
  const [error, setError] = useState('')

  async function reload() {
    const [t, m, tb] = await Promise.all([
      api<Team[]>(`/leagues/${league.id}/teams`),
      api<Match[]>(`/leagues/${league.id}/matches`),
      api<TableRow[]>(`/leagues/${league.id}/table`),
    ])
    setTeams(t)
    setMatches(m)
    setTable(tb)
  }

  useEffect(() => {
    reload().catch((err) => setError((err as Error).message))
  }, [])

  async function run(action: () => Promise<unknown>) {
    setError('')
    try {
      await action()
      await reload()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  function addTeam(e: FormEvent) {
    e.preventDefault()
    run(async () => {
      await api(`/leagues/${league.id}/teams`, 'POST', { name: teamName })
      setTeamName('')
    })
  }

  function addMatch(e: FormEvent) {
    e.preventDefault()
    run(() =>
      api(`/leagues/${league.id}/matches`, 'POST', {
        home_team_id: Number(form.home),
        away_team_id: Number(form.away),
        home_score: Number(form.homeScore),
        away_score: Number(form.awayScore),
        played_on: form.playedOn,
      }),
    )
  }

  const teamNameOf = (id: number) => teams.find((t) => t.id === id)?.name ?? '?'

  return (
    <>
      {error && <p className="error">{error}</p>}

      <section className="card">
        <h2>{league.name} 順位表</h2>
        <table>
          <thead>
            <tr>
              <th>順位</th><th className="left">チーム</th><th>試合</th><th>勝</th><th>分</th><th>敗</th>
              <th>得点</th><th>失点</th><th>得失点差</th><th>勝点</th>
            </tr>
          </thead>
          <tbody>
            {table.map((r) => (
              <tr key={r.team_id}>
                <td>{r.position}</td><td className="left">{r.team_name}</td><td>{r.played}</td>
                <td>{r.won}</td><td>{r.drawn}</td><td>{r.lost}</td><td>{r.goals_for}</td><td>{r.goals_against}</td>
                <td>{r.goal_diff > 0 ? `+${r.goal_diff}` : r.goal_diff}</td><td className="points">{r.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {table.length === 0 && <p className="muted">チームを登録すると順位表が表示されます。</p>}
        <p className="muted">並び順：勝点 → 得失点差 → 総得点 → チーム名</p>
      </section>

      <section className="card">
        <h2>試合結果</h2>
        <form className="row" onSubmit={addMatch}>
          <input type="date" value={form.playedOn} onChange={(e) => setForm({ ...form, playedOn: e.target.value })} required />
          <select value={form.home} onChange={(e) => setForm({ ...form, home: e.target.value })} required>
            <option value="">ホーム</option>
            {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <input type="number" min={0} max={99} className="score" value={form.homeScore}
            onChange={(e) => setForm({ ...form, homeScore: e.target.value })} required />
          <span>-</span>
          <input type="number" min={0} max={99} className="score" value={form.awayScore}
            onChange={(e) => setForm({ ...form, awayScore: e.target.value })} required />
          <select value={form.away} onChange={(e) => setForm({ ...form, away: e.target.value })} required>
            <option value="">アウェイ</option>
            {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <button type="submit">登録</button>
        </form>
        <table>
          <tbody>
            {matches.map((m) => (
              <tr key={m.id}>
                <td>{m.played_on}</td>
                <td className="right">{teamNameOf(m.home_team_id)}</td>
                <td className="points">{m.home_score} - {m.away_score}</td>
                <td className="left">{teamNameOf(m.away_team_id)}</td>
                <td><button className="danger" onClick={() => run(() => api(`/matches/${m.id}`, 'DELETE'))}>削除</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        {matches.length === 0 && <p className="muted">まだ試合結果がありません。</p>}
      </section>

      <section className="card">
        <h2>チーム</h2>
        <form className="row" onSubmit={addTeam}>
          <input placeholder="チーム名" value={teamName} onChange={(e) => setTeamName(e.target.value)} required />
          <button type="submit">追加</button>
        </form>
        <ul>
          {teams.map((t) => (
            <li key={t.id}>
              {t.name}{' '}
              <button className="danger"
                onClick={() => confirm(`「${t.name}」と、その試合結果を削除しますか？`) && run(() => api(`/teams/${t.id}`, 'DELETE'))}>
                削除
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
