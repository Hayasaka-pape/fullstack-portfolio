import { useState, type FormEvent } from 'react'
import { api } from './api'
import Dashboard from './Dashboard'
import { InitiativeDetail, InitiativeList } from './Initiatives'

export type View = { name: 'dashboard' } | { name: 'list' } | { name: 'detail'; id?: number }

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('token'))
  const [view, setView] = useState<View>({ name: 'dashboard' })

  if (!token) return <Auth onLogin={setToken} />

  const logout = () => {
    localStorage.removeItem('token')
    setToken(null)
  }

  return (
    <>
      <nav>
        <strong>Mission Control</strong>
        <button onClick={() => setView({ name: 'dashboard' })}>ダッシュボード</button>
        <button onClick={() => setView({ name: 'list' })}>取り組み一覧</button>
        <button onClick={logout}>ログアウト</button>
      </nav>
      <main>
        {view.name === 'dashboard' && <Dashboard go={setView} />}
        {view.name === 'list' && <InitiativeList go={setView} />}
        {view.name === 'detail' && <InitiativeDetail key={view.id ?? 'new'} id={view.id} go={setView} />}
      </main>
    </>
  )
}

function Auth({ onLogin }: { onLogin: (token: string) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [form, setForm] = useState({ email: '', name: '', password: '' })
  const [error, setError] = useState('')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      if (mode === 'register') await api('/auth/register', 'POST', form)
      const { access_token } = await api<{ access_token: string }>('/auth/login', 'POST', {
        email: form.email,
        password: form.password,
      })
      localStorage.setItem('token', access_token)
      onLogin(access_token)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <main className="auth">
      <h1>{mode === 'login' ? 'ログイン' : 'ユーザー登録'}</h1>
      <form onSubmit={submit}>
        <label>
          メールアドレス
          <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        {mode === 'register' && (
          <label>
            名前
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
        )}
        <label>
          パスワード（8文字以上）
          <input type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        {error && <p className="error">{error}</p>}
        <button type="submit">{mode === 'login' ? 'ログイン' : '登録してログイン'}</button>
      </form>
      <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
        {mode === 'login' ? 'アカウントを作成する' : 'ログインに戻る'}
      </button>
    </main>
  )
}
