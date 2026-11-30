import { useEffect, useState, type FormEvent } from 'react'

type User = { id: number; name: string; created_at: string }
type Post = {
  id: number
  title: string
  body: string
  status: 'draft' | 'published'
  published_at: string | null
  created_at: string
  updated_at: string
  author: User
  tags: string[]
}
type Author = User & { posts: Post[] }

// 画面遷移は state で切り替える（ルーティングライブラリは使わない）
type View =
  | { page: 'list'; tag?: string }
  | { page: 'post'; id: number }
  | { page: 'edit'; id?: number }
  | { page: 'author'; id: number }
  | { page: 'login' }
type Go = (v: View) => void

const LIMIT = 10

async function api<T>(path: string, token?: string | null, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    throw new Error(
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((e: { msg: string }) => e.msg).join(' / ')
          : `HTTP ${res.status}`,
    )
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

// JWT の sub（ユーザーID）を読むだけ。検証はサーバー側で行う
function userIdFromToken(token: string | null): number | null {
  if (!token) return null
  try {
    return Number(JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).sub)
  } catch {
    return null
  }
}

const fmt = (s: string | null) => (s ? new Date(s).toLocaleString('ja-JP') : '')

export default function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('token'))
  const [view, setView] = useState<View>({ page: 'list' })

  function login(t: string) {
    localStorage.setItem('token', t)
    setToken(t)
    setView({ page: 'edit' })
  }
  function logout() {
    localStorage.removeItem('token')
    setToken(null)
    setView({ page: 'list' })
  }

  let content
  if (view.page === 'list') content = <PostList key={view.tag ?? ''} initialTag={view.tag} go={setView} />
  else if (view.page === 'post') content = <PostDetail id={view.id} token={token} go={setView} />
  else if (view.page === 'author') content = <AuthorPage id={view.id} go={setView} />
  else if (view.page === 'edit' && token) content = <Editor key={view.id ?? 'new'} id={view.id} token={token} go={setView} />
  else content = <Login onLogin={login} />

  return (
    <>
      <header style={{ display: 'flex', gap: '1rem', alignItems: 'center', borderBottom: '1px solid #ddd' }}>
        <h1 style={{ marginRight: 'auto' }}>Blog</h1>
        <button onClick={() => setView({ page: 'list' })}>記事一覧</button>
        {token ? (
          <>
            <button onClick={() => setView({ page: 'edit' })}>執筆</button>
            <button onClick={logout}>ログアウト</button>
          </>
        ) : (
          <button onClick={() => setView({ page: 'login' })}>ログイン</button>
        )}
      </header>
      <main>{content}</main>
    </>
  )
}

function PostSummary({ post, go }: { post: Post; go: Go }) {
  return (
    <li style={{ marginBottom: '1rem' }}>
      <button className="link" onClick={() => go({ page: 'post', id: post.id })}>
        <strong>{post.title}</strong>
      </button>
      <div className="meta">
        <button className="link" onClick={() => go({ page: 'author', id: post.author.id })}>
          {post.author.name}
        </button>{' '}
        · {fmt(post.published_at)}{' '}
        {post.tags.map((t) => (
          <button key={t} className="link tag" onClick={() => go({ page: 'list', tag: t })}>
            #{t}
          </button>
        ))}
      </div>
    </li>
  )
}

function PostList({ initialTag, go }: { initialTag?: string; go: Go }) {
  const [input, setInput] = useState('')
  const [q, setQ] = useState('')
  const [tag, setTag] = useState(initialTag ?? '')
  const [offset, setOffset] = useState(0)
  const [posts, setPosts] = useState<Post[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    const params = new URLSearchParams({ limit: String(LIMIT), offset: String(offset) })
    if (q) params.set('q', q)
    if (tag) params.set('tag', tag)
    api<Post[]>(`/posts?${params}`).then(
      (r) => {
        setPosts(r)
        setError('')
      },
      (e: Error) => setError(e.message),
    )
  }, [q, tag, offset])

  function search(e: FormEvent) {
    e.preventDefault()
    setQ(input.trim())
    setOffset(0)
  }

  return (
    <section>
      <h2>記事一覧</h2>
      <form onSubmit={search} style={{ display: 'flex', gap: '.5rem' }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="タイトル・本文を検索" />
        <button style={{ marginBottom: '.5rem' }}>検索</button>
      </form>
      {tag && (
        <p>
          タグ: #{tag}{' '}
          <button
            className="link"
            onClick={() => {
              setTag('')
              setOffset(0)
            }}
          >
            解除
          </button>
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {posts.length === 0 ? <p>記事がありません。</p> : null}
      <ul style={{ listStyle: 'none', padding: 0 }}>
        {posts.map((p) => (
          <PostSummary key={p.id} post={p} go={go} />
        ))}
      </ul>
      <div style={{ display: 'flex', gap: '.5rem' }}>
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>
          前へ
        </button>
        <button disabled={posts.length < LIMIT} onClick={() => setOffset(offset + LIMIT)}>
          次へ
        </button>
      </div>
    </section>
  )
}

function PostDetail({ id, token, go }: { id: number; token: string | null; go: Go }) {
  const [post, setPost] = useState<Post | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Post>(`/posts/${id}`, token).then(setPost, (e: Error) => setError(e.message))
  }, [id, token])

  if (error) return <p className="error">{error}</p>
  if (!post) return <p>読み込み中…</p>
  return (
    <article>
      <h2>
        {post.status === 'draft' && <span className="meta">[下書き] </span>}
        {post.title}
      </h2>
      <div className="meta">
        <button className="link" onClick={() => go({ page: 'author', id: post.author.id })}>
          {post.author.name}
        </button>{' '}
        · {post.published_at ? `公開 ${fmt(post.published_at)}` : '未公開'} · 更新 {fmt(post.updated_at)}
      </div>
      <p>
        {post.tags.map((t) => (
          <button key={t} className="link tag" onClick={() => go({ page: 'list', tag: t })}>
            #{t}
          </button>
        ))}
      </p>
      <p style={{ whiteSpace: 'pre-wrap' }}>{post.body}</p>
      {userIdFromToken(token) === post.author.id && (
        <button onClick={() => go({ page: 'edit', id: post.id })}>編集</button>
      )}
    </article>
  )
}

function AuthorPage({ id, go }: { id: number; go: Go }) {
  const [author, setAuthor] = useState<Author | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Author>(`/authors/${id}`).then(setAuthor, (e: Error) => setError(e.message))
  }, [id])

  if (error) return <p className="error">{error}</p>
  if (!author) return <p>読み込み中…</p>
  return (
    <section>
      <h2>{author.name}</h2>
      <p className="meta">登録日 {fmt(author.created_at)} · 公開記事 {author.posts.length} 件</p>
      <ul style={{ listStyle: 'none', padding: 0 }}>
        {author.posts.map((p) => (
          <PostSummary key={p.id} post={p} go={go} />
        ))}
      </ul>
    </section>
  )
}

function Editor({ id, token, go }: { id?: number; token: string; go: Go }) {
  const [mine, setMine] = useState<Post[]>([])
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [tags, setTags] = useState('')
  const [status, setStatus] = useState<Post['status']>('draft')
  const [error, setError] = useState('')

  useEffect(() => {
    api<Post[]>('/posts/mine', token).then(setMine, (e: Error) => setError(e.message))
  }, [token])

  useEffect(() => {
    if (id === undefined) return
    api<Post>(`/posts/${id}`, token).then(
      (p) => {
        setTitle(p.title)
        setBody(p.body)
        setTags(p.tags.join(', '))
        setStatus(p.status)
      },
      (e: Error) => setError(e.message),
    )
  }, [id, token])

  async function save(e: FormEvent) {
    e.preventDefault()
    const data = { title, body, status, tags: tags.split(',').map((t) => t.trim()).filter(Boolean) }
    try {
      const p =
        id === undefined
          ? await api<Post>('/posts', token, 'POST', data)
          : await api<Post>(`/posts/${id}`, token, 'PATCH', data)
      go({ page: 'post', id: p.id })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function remove() {
    if (id === undefined || !confirm('この記事を削除しますか？')) return
    try {
      await api(`/posts/${id}`, token, 'DELETE')
      go({ page: 'list' })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <section>
      <h2>{id === undefined ? '新規作成' : '記事の編集'}</h2>
      {error && <p className="error">{error}</p>}
      <form onSubmit={save}>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="タイトル" required maxLength={200} />
        <textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="本文" rows={12} />
        <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="タグ（カンマ区切り）" />
        <select value={status} onChange={(e) => setStatus(e.target.value as Post['status'])}>
          <option value="draft">下書き</option>
          <option value="published">公開</option>
        </select>
        <div style={{ display: 'flex', gap: '.5rem' }}>
          <button>保存</button>
          {id !== undefined && (
            <button type="button" onClick={remove}>
              削除
            </button>
          )}
        </div>
      </form>

      <h3>自分の記事（下書き含む）</h3>
      <button onClick={() => go({ page: 'edit' })}>新規作成</button>
      <ul>
        {mine.map((p) => (
          <li key={p.id}>
            [{p.status === 'draft' ? '下書き' : '公開'}]{' '}
            <button className="link" onClick={() => go({ page: 'edit', id: p.id })}>
              {p.title}
            </button>{' '}
            <span className="meta">更新 {fmt(p.updated_at)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      if (mode === 'register') await api('/auth/register', null, 'POST', { email, name, password })
      const r = await api<{ access_token: string }>('/auth/login', null, 'POST', { email, password })
      onLogin(r.access_token)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <section style={{ maxWidth: 360 }}>
      <h2>{mode === 'login' ? 'ログイン' : 'ユーザー登録'}</h2>
      {error && <p className="error">{error}</p>}
      <form onSubmit={submit}>
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="メールアドレス" required />
        {mode === 'register' && (
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="表示名" required maxLength={100} />
        )}
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="パスワード（8文字以上）"
          required
          minLength={mode === 'register' ? 8 : undefined}
        />
        <button>{mode === 'login' ? 'ログイン' : '登録してログイン'}</button>
      </form>
      <p>
        <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? 'アカウントを作成する' : 'ログインに戻る'}
        </button>
      </p>
    </section>
  )
}
