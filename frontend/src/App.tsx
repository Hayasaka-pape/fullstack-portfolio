import { useEffect, useState, type FormEvent } from 'react'
import { api, type League } from './api'
import LeagueView from './LeagueView'

function Auth({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      if (mode === 'register') await api('/auth/register', 'POST', { email, name, password })
      const { access_token } = await api<{ access_token: string }>('/auth/login', 'POST', { email, password })
      localStorage.setItem('token', access_token)
      onLogin()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>{mode === 'login' ? 'ログイン' : 'ユーザー登録'}</h2>
      <input type="email" placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} required />
      {mode === 'register' && (
        <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} required />
      )}
      <input type="password" placeholder="パスワード（8文字以上）" value={password}
        onChange={(e) => setPassword(e.target.value)} required />
      <button type="submit">{mode === 'login' ? 'ログイン' : '登録してログイン'}</button>
      {error && <p className="error">{error}</p>}
      <button type="button" className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
        {mode === 'login' ? 'アカウントを作成する' : 'ログインに戻る'}
      </button>
    </form>
  )
}

export default function App() {
  const [loggedIn, setLoggedIn] = useState(!!localStorage.getItem('token'))
  const [leagues, setLeagues] = useState<League[]>([])
  const [selected, setSelected] = useState<League | null>(null)
  const [newName, setNewName] = useState('')
  const [error, setError] = useState('')

  async function loadLeagues() {
    try {
      setLeagues(await api<League[]>('/leagues'))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  useEffect(() => {
    if (loggedIn) loadLeagues()
  }, [loggedIn])

  function logout() {
    localStorage.removeItem('token')
    setLoggedIn(false)
    setSelected(null)
  }

  async function createLeague(e: FormEvent) {
    e.preventDefault()
    try {
      const league = await api<League>('/leagues', 'POST', { name: newName })
      setNewName('')
      await loadLeagues()
      setSelected(league)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function deleteLeague(league: League) {
    if (!confirm(`リーグ「${league.name}」を削除しますか？（チームと試合も削除されます）`)) return
    try {
      await api(`/leagues/${league.id}`, 'DELETE')
      setSelected(null)
      await loadLeagues()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <div className="container">
      <header>
        <h1>Football Stats</h1>
        {loggedIn && <button className="link" onClick={logout}>ログアウト</button>}
      </header>
      {!loggedIn ? (
        <Auth onLogin={() => setLoggedIn(true)} />
      ) : (
        <>
          <section className="card">
            <h2>リーグ</h2>
            <div className="row">
              <select value={selected?.id ?? ''}
                onChange={(e) => setSelected(leagues.find((l) => l.id === Number(e.target.value)) ?? null)}>
                <option value="">リーグを選択</option>
                {leagues.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </select>
              {selected && <button className="danger" onClick={() => deleteLeague(selected)}>削除</button>}
            </div>
            <form className="row" onSubmit={createLeague}>
              <input placeholder="新しいリーグ名" value={newName} onChange={(e) => setNewName(e.target.value)} required />
              <button type="submit">作成</button>
            </form>
            {error && <p className="error">{error}</p>}
          </section>
          {selected && <LeagueView key={selected.id} league={selected} />}
        </>
      )}
    </div>
  )
}
