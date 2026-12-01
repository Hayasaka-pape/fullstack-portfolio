import { FormEvent, useCallback, useEffect, useState } from 'react'
import { api, Subscription, SubscriptionInput, SubscriptionList } from './api'

// 金額表示。月額換算合計（小数第1位まで）はここで整数円に四捨五入する
const yen = (n: number) => `¥${Math.round(n).toLocaleString('ja-JP')}`

const cycleLabel = { monthly: '月額', yearly: '年額' }

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('token'))

  const saveToken = (t: string | null) => {
    if (t) localStorage.setItem('token', t)
    else localStorage.removeItem('token')
    setToken(t)
  }

  return (
    <main style={{ maxWidth: 720, margin: '2rem auto', fontFamily: 'sans-serif' }}>
      <h1>Subscriptions</h1>
      {token ? <Ledger token={token} onLogout={() => saveToken(null)} /> : <AuthForm onLogin={saveToken} />}
    </main>
  )
}

function AuthForm({ onLogin }: { onLogin: (token: string) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      if (mode === 'register') await api('/auth/register', null, 'POST', { email, name, password })
      const res = await api<{ access_token: string }>('/auth/login', null, 'POST', { email, password })
      onLogin(res.access_token)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <form onSubmit={submit}>
      <h2>{mode === 'login' ? 'ログイン' : 'ユーザー登録'}</h2>
      <p><input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required /></p>
      {mode === 'register' && (
        <p><input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required /></p>
      )}
      <p><input type="password" placeholder="パスワード（8文字以上）" value={password} onChange={(e) => setPassword(e.target.value)} required /></p>
      {error && <p style={{ color: 'crimson' }}>{error}</p>}
      <button type="submit">{mode === 'login' ? 'ログイン' : '登録してログイン'}</button>{' '}
      <button type="button" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
        {mode === 'login' ? '新規登録へ' : 'ログインへ'}
      </button>
    </form>
  )
}

function Ledger({ token, onLogout }: { token: string; onLogout: () => void }) {
  const [list, setList] = useState<SubscriptionList | null>(null)
  const [editing, setEditing] = useState<Subscription | 'new' | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api<SubscriptionList>('/subscriptions', token).then(
      (l) => {
        setError('')
        setList(l)
      },
      (err: Error & { status?: number }) => {
        if (err.status === 401) onLogout()
        else setError(err.message)
      },
    )
  }, [token, onLogout])

  useEffect(load, [load])

  const remove = async (sub: Subscription) => {
    if (!confirm(`${sub.name} を削除しますか？`)) return
    try {
      await api(`/subscriptions/${sub.id}`, token, 'DELETE')
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  if (editing) {
    return (
      <SubscriptionForm
        token={token}
        initial={editing === 'new' ? null : editing}
        onDone={() => {
          setEditing(null)
          load()
        }}
      />
    )
  }

  return (
    <>
      <p>
        <button onClick={() => setEditing('new')}>サブスクを登録</button>{' '}
        <button onClick={onLogout}>ログアウト</button>
      </p>
      {error && <p style={{ color: 'crimson' }}>{error}</p>}
      {list && (
        <>
          <section>
            <p>月額換算の合計：<strong>{yen(list.summary.monthly_equivalent_total)}</strong>（年額は12で割って換算）</p>
            <p>年間の支払い合計：<strong>{yen(list.summary.annual_total)}</strong>（月額×12回＋年額×1回）</p>
          </section>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead>
              <tr><th align="left">サービス</th><th align="right">金額</th><th>サイクル</th><th>次回更新日</th><th align="left">メモ</th><th /></tr>
            </thead>
            <tbody>
              {list.items.map((sub) => (
                <tr key={sub.id}>
                  <td>{sub.name}</td>
                  <td align="right">{yen(sub.amount)}</td>
                  <td align="center">{cycleLabel[sub.cycle]}</td>
                  <td align="center">{sub.next_renewal_on}</td>
                  <td>{sub.memo}</td>
                  <td>
                    <button onClick={() => setEditing(sub)}>編集</button>{' '}
                    <button onClick={() => remove(sub)}>削除</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.items.length === 0 && <p>まだ登録がありません。</p>}
        </>
      )}
    </>
  )
}

function SubscriptionForm({ token, initial, onDone }: { token: string; initial: Subscription | null; onDone: () => void }) {
  const [form, setForm] = useState({
    name: initial?.name ?? '',
    amount: initial ? String(initial.amount) : '',
    cycle: initial?.cycle ?? 'monthly',
    next_renewal_on: initial?.next_renewal_on ?? '',
    memo: initial?.memo ?? '',
  })
  const [error, setError] = useState('')

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value })

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    const body: SubscriptionInput = { ...form, amount: Number(form.amount), memo: form.memo || null }
    try {
      if (initial) await api(`/subscriptions/${initial.id}`, token, 'PATCH', body)
      else await api('/subscriptions', token, 'POST', body)
      onDone()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <form onSubmit={submit}>
      <h2>{initial ? 'サブスクを編集' : 'サブスクを登録'}</h2>
      <p><label>サービス名 <input value={form.name} onChange={set('name')} required /></label></p>
      <p><label>金額（円） <input type="number" min={1} value={form.amount} onChange={set('amount')} required /></label></p>
      <p>
        <label>請求サイクル{' '}
          <select value={form.cycle} onChange={set('cycle')}>
            <option value="monthly">月額</option>
            <option value="yearly">年額</option>
          </select>
        </label>
      </p>
      <p><label>次回更新日 <input type="date" value={form.next_renewal_on} onChange={set('next_renewal_on')} required /></label></p>
      <p><label>メモ（任意） <input value={form.memo} onChange={set('memo')} /></label></p>
      {error && <p style={{ color: 'crimson' }}>{error}</p>}
      <button type="submit">保存</button>{' '}
      <button type="button" onClick={onDone}>キャンセル</button>
    </form>
  )
}
