import { useEffect, useState, type FormEvent } from 'react'
import type { View } from './App'
import {
  api, AREA_LABEL, fmtDateTime, PRIORITY_LABEL, STATUS_LABEL,
  type Area, type Initiative, type Log, type Priority, type Status,
} from './api'

type Go = (v: View) => void

function Options({ labels }: { labels: Record<string, string> }) {
  return (
    <>
      {Object.entries(labels).map(([k, v]) => (
        <option key={k} value={k}>
          {v}
        </option>
      ))}
    </>
  )
}

export function InitiativeList({ go }: { go: Go }) {
  const [items, setItems] = useState<Initiative[]>([])
  const [area, setArea] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    const q = new URLSearchParams()
    if (area) q.set('area', area)
    if (status) q.set('status', status)
    api<Initiative[]>(`/initiatives?${q}`).then(setItems).catch((e) => setError(e.message))
  }, [area, status])

  return (
    <>
      <h1>取り組み一覧</h1>
      <div className="toolbar">
        <select value={area} onChange={(e) => setArea(e.target.value)}>
          <option value="">領域：すべて</option>
          <Options labels={AREA_LABEL} />
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">状態：すべて</option>
          <Options labels={STATUS_LABEL} />
        </select>
        <button onClick={() => go({ name: 'detail' })}>＋ 新規登録</button>
      </div>
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>タイトル</th>
            <th>領域</th>
            <th>状態</th>
            <th>優先度</th>
            <th>次の一手</th>
            <th>期限</th>
            <th>見直し日</th>
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id} className="clickable" onClick={() => go({ name: 'detail', id: i.id })}>
              <td>{i.title}</td>
              <td>{AREA_LABEL[i.area]}</td>
              <td>{STATUS_LABEL[i.status]}</td>
              <td>{PRIORITY_LABEL[i.priority]}</td>
              <td>{i.next_action}</td>
              <td>{i.next_action_due}</td>
              <td>{i.review_on}</td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr>
              <td colSpan={7}>該当する取り組みはありません</td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  )
}

const EMPTY = {
  title: '',
  area: 'career' as Area,
  status: 'active' as Status,
  priority: 'medium' as Priority,
  next_action: '',
  next_action_due: '',
  review_on: '',
}

export function InitiativeDetail({ id, go }: { id?: number; go: Go }) {
  const [form, setForm] = useState(EMPTY)
  const [logs, setLogs] = useState<Log[]>([])
  const [logBody, setLogBody] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const loadLogs = () => api<Log[]>(`/initiatives/${id}/logs`).then(setLogs)

  useEffect(() => {
    if (!id) return
    api<Initiative>(`/initiatives/${id}`)
      .then((i) =>
        setForm({
          title: i.title,
          area: i.area,
          status: i.status,
          priority: i.priority,
          next_action: i.next_action ?? '',
          next_action_due: i.next_action_due ?? '',
          review_on: i.review_on ?? '',
        }),
      )
      .then(loadLogs)
      .catch((e) => setError(e.message))
  }, [id])

  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setMessage('')
    // 空欄は null（未設定）として送る
    const body = {
      ...form,
      next_action: form.next_action || null,
      next_action_due: form.next_action_due || null,
      review_on: form.review_on || null,
    }
    try {
      if (id) {
        await api(`/initiatives/${id}`, 'PATCH', body)
        setMessage('保存しました')
      } else {
        const created = await api<Initiative>('/initiatives', 'POST', body)
        go({ name: 'detail', id: created.id })
      }
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const remove = async () => {
    if (!confirm(`「${form.title}」を削除しますか？（進捗ログも消えます）`)) return
    try {
      await api(`/initiatives/${id}`, 'DELETE')
      go({ name: 'list' })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const addLog = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api(`/initiatives/${id}/logs`, 'POST', { body: logBody })
      setLogBody('')
      loadLogs().catch((err: Error) => setError(err.message))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <>
      <div className="toolbar">
        <button onClick={() => go({ name: 'list' })}>← 一覧へ</button>
      </div>
      <h1>{id ? '取り組みの詳細' : '取り組みを登録'}</h1>
      <form onSubmit={save} className="card">
        <label>
          タイトル
          <input required value={form.title} onChange={set('title')} />
        </label>
        <div className="row">
          <label>
            領域
            <select value={form.area} onChange={set('area')}>
              <Options labels={AREA_LABEL} />
            </select>
          </label>
          <label>
            状態
            <select value={form.status} onChange={set('status')}>
              <Options labels={STATUS_LABEL} />
            </select>
          </label>
          <label>
            優先度
            <select value={form.priority} onChange={set('priority')}>
              <Options labels={PRIORITY_LABEL} />
            </select>
          </label>
        </div>
        <label>
          次の一手（任意）
          <input value={form.next_action} onChange={set('next_action')} />
        </label>
        <div className="row">
          <label>
            次の一手の期限（任意）
            <input type="date" value={form.next_action_due} onChange={set('next_action_due')} />
          </label>
          <label>
            見直し日（任意）
            <input type="date" value={form.review_on} onChange={set('review_on')} />
          </label>
        </div>
        {error && <p className="error">{error}</p>}
        {message && <p className="hint">{message}</p>}
        <button type="submit">{id ? '保存' : '登録'}</button>
        {id && (
          <button type="button" onClick={remove}>
            削除
          </button>
        )}
      </form>

      {id && (
        <section>
          <h2>進捗ログ</h2>
          <ul className="logs">
            {logs.map((l) => (
              <li key={l.id}>
                <span className="hint">{fmtDateTime(l.created_at)}</span> {l.body}
              </li>
            ))}
            {logs.length === 0 && <li className="hint">まだ記録がありません</li>}
          </ul>
          <form onSubmit={addLog} className="card">
            <label>
              メモを追記（編集・削除はできません）
              <textarea required rows={3} value={logBody} onChange={(e) => setLogBody(e.target.value)} />
            </label>
            <button type="submit">追記</button>
          </form>
        </section>
      )}
    </>
  )
}
