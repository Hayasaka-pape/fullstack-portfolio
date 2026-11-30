import { useState, type FormEvent } from 'react'
import { api } from './api'
import Clients from './Clients'
import { InvoiceDetail, InvoiceForm, InvoiceList } from './Invoices'

export type View =
  | { name: 'invoices' }
  | { name: 'clients' }
  | { name: 'invoiceForm'; id?: number }
  | { name: 'invoiceDetail'; id: number }

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('token'))
  const [view, setView] = useState<View>({ name: 'invoices' })

  if (!token) return <Auth onLogin={setToken} />

  const logout = () => {
    localStorage.removeItem('token')
    setToken(null)
  }

  return (
    <>
      <nav className="no-print">
        <strong>Invoice</strong>
        <button onClick={() => setView({ name: 'invoices' })}>請求書・見積書</button>
        <button onClick={() => setView({ name: 'clients' })}>取引先</button>
        <button onClick={logout}>ログアウト</button>
      </nav>
      <main>
        {view.name === 'invoices' && <InvoiceList go={setView} />}
        {view.name === 'clients' && <Clients />}
        {view.name === 'invoiceForm' && <InvoiceForm key={view.id ?? 'new'} id={view.id} go={setView} />}
        {view.name === 'invoiceDetail' && <InvoiceDetail id={view.id} go={setView} />}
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
            氏名（屋号）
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
