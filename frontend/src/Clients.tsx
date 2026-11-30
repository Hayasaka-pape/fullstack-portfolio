import { useEffect, useState, type FormEvent } from 'react'
import { api, type Client } from './api'

const EMPTY = { name: '', address: '', email: '' }

export default function Clients() {
  const [clients, setClients] = useState<Client[]>([])
  const [form, setForm] = useState(EMPTY)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [error, setError] = useState('')

  const load = () => api<Client[]>('/clients').then(setClients).catch((e) => setError(e.message))
  useEffect(() => {
    load()
  }, [])

  const reset = () => {
    setForm(EMPTY)
    setEditingId(null)
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    const body = { ...form, email: form.email || null }
    try {
      if (editingId) await api(`/clients/${editingId}`, 'PATCH', body)
      else await api('/clients', 'POST', body)
      reset()
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const edit = (c: Client) => {
    setEditingId(c.id)
    setForm({ name: c.name, address: c.address, email: c.email ?? '' })
  }

  const remove = async (c: Client) => {
    if (!confirm(`「${c.name}」を削除しますか？`)) return
    setError('')
    try {
      await api(`/clients/${c.id}`, 'DELETE')
      if (editingId === c.id) reset()
      load()
    } catch (err) {
      setError((err as Error).message === 'Client has invoices' ? '請求書・見積書がある取引先は削除できません' : (err as Error).message)
    }
  }

  return (
    <>
      <h1>取引先</h1>
      <form onSubmit={submit} className="card">
        <h2>{editingId ? '取引先を編集' : '取引先を登録'}</h2>
        <label>
          会社名／氏名
          <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label>
          住所
          <input required value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </label>
        <label>
          メール（任意）
          <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        {error && <p className="error">{error}</p>}
        <button type="submit">{editingId ? '更新' : '登録'}</button>
        {editingId && (
          <button type="button" onClick={reset}>
            キャンセル
          </button>
        )}
      </form>
      <table>
        <thead>
          <tr>
            <th>会社名／氏名</th>
            <th>住所</th>
            <th>メール</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {clients.map((c) => (
            <tr key={c.id}>
              <td>{c.name}</td>
              <td>{c.address}</td>
              <td>{c.email}</td>
              <td>
                <button onClick={() => edit(c)}>編集</button>
                <button onClick={() => remove(c)}>削除</button>
              </td>
            </tr>
          ))}
          {clients.length === 0 && (
            <tr>
              <td colSpan={4}>取引先がまだありません</td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  )
}
