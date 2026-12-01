import { useEffect, useState } from 'react'
import type { View } from './App'
import { AREA_LABEL, api, fmtDateTime, STATUS_LABEL, type Dashboard as Data, type Initiative } from './api'

export default function Dashboard({ go }: { go: (v: View) => void }) {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Data>('/dashboard').then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="error">{error}</p>
  if (!data) return <p>読み込み中…</p>

  const open = (i: Initiative) => go({ name: 'detail', id: i.id })
  const alerts = [
    ...data.overdue_actions.map((i) => ({ i, kind: '次の一手の期限切れ', date: i.next_action_due })),
    ...data.overdue_reviews.map((i) => ({ i, kind: '見直し日超過', date: i.review_on })),
  ]

  return (
    <>
      <h1>ダッシュボード</h1>
      <p className="hint">基準日：{data.today}（APP_TZ の当日。既定は日本時間）</p>
      <div className="row">
        <section className="card">
          <h2>状態別</h2>
          <Counts labels={STATUS_LABEL} counts={data.status_counts} />
        </section>
        <section className="card">
          <h2>領域別</h2>
          <Counts labels={AREA_LABEL} counts={data.area_counts} />
        </section>
      </div>

      <h2>アラート（{alerts.length}）</h2>
      <table>
        <thead>
          <tr>
            <th>種類</th>
            <th>日付</th>
            <th>取り組み</th>
            <th>次の一手</th>
          </tr>
        </thead>
        <tbody>
          {alerts.map(({ i, kind, date }) => (
            <tr key={`${kind}-${i.id}`} className="clickable alert" onClick={() => open(i)}>
              <td>{kind}</td>
              <td>{date}</td>
              <td>{i.title}</td>
              <td>{i.next_action}</td>
            </tr>
          ))}
          {alerts.length === 0 && (
            <tr>
              <td colSpan={4}>アラートはありません</td>
            </tr>
          )}
        </tbody>
      </table>

      <h2>直近7日の更新</h2>
      <table>
        <thead>
          <tr>
            <th>更新日時</th>
            <th>取り組み</th>
            <th>状態</th>
          </tr>
        </thead>
        <tbody>
          {data.recent.map((i) => (
            <tr key={i.id} className="clickable" onClick={() => open(i)}>
              <td>{fmtDateTime(i.updated_at)}</td>
              <td>{i.title}</td>
              <td>{STATUS_LABEL[i.status]}</td>
            </tr>
          ))}
          {data.recent.length === 0 && (
            <tr>
              <td>直近7日に更新された取り組みはありません</td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  )
}

function Counts<K extends string>({ labels, counts }: { labels: Record<K, string>; counts: Record<K, number> }) {
  return (
    <table>
      <tbody>
        {(Object.keys(labels) as K[]).map((k) => (
          <tr key={k}>
            <td>{labels[k]}</td>
            <td className="num">{counts[k]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
