import { useCallback, useEffect, useState, type FormEvent } from 'react'

type Recipe = {
  id: number
  title: string
  description: string
  instructions: string
  minutes: number
  author: string
  tags: { id: number; name: string }[]
  ingredients: { id: number; name: string; amount: string }[]
}

const FIELDS = 'id title description instructions minutes author tags { id name } ingredients { id name amount }'

async function gql<T>(query: string, variables: Record<string, unknown>): Promise<T> {
  const res = await fetch('/api/graphql', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, variables }),
  })
  // バックエンド停止時など JSON でない応答は、意味の伝わらない SyntaxError
  // にせず HTTP ステータスで伝える
  if (!res.headers.get('content-type')?.includes('json')) {
    throw new Error(`HTTP ${res.status}`)
  }
  const body = await res.json()
  if (body.errors) throw new Error(body.errors[0].message)
  return body.data
}

function toMessage(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

const emptyForm = { title: '', description: '', instructions: '', minutes: '', author: '', tags: '', ingredients: '' }

// 材料は「名前:分量」を1行ずつ
function parseIngredients(text: string) {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [name, ...rest] = line.split(':')
      return { name: name.trim(), amount: rest.join(':').trim() }
    })
}

export default function App() {
  const [recipes, setRecipes] = useState<Recipe[]>([])
  const [author, setAuthor] = useState('')
  const [tag, setTag] = useState('')
  const [form, setForm] = useState(emptyForm)
  const [error, setError] = useState('')

  const load = useCallback(async (isStale?: () => boolean) => {
    try {
      const data = await gql<{ recipes: Recipe[] }>(
        `query ($author: String, $tag: String) { recipes(author: $author, tag: $tag) { ${FIELDS} } }`,
        { author: author || null, tag: tag || null },
      )
      // 1文字入力するたびに load が走るため、先に出したリクエストの応答が
      // 後から届いて古い絞り込み結果で上書きしないよう、stale なら捨てる
      if (isStale?.()) return
      setRecipes(data.recipes)
      setError('')
    } catch (e) {
      if (isStale?.()) return
      setError(toMessage(e))
    }
  }, [author, tag])

  useEffect(() => {
    let stale = false
    load(() => stale)
    return () => {
      stale = true
    }
  }, [load])

  async function create(e: FormEvent) {
    e.preventDefault()
    try {
      await gql(`mutation ($input: RecipeInput!) { createRecipe(input: $input) { id } }`, {
        input: {
          title: form.title,
          description: form.description,
          instructions: form.instructions,
          minutes: Number(form.minutes),
          author: form.author,
          tags: form.tags.split(',').map((t) => t.trim()).filter(Boolean),
          ingredients: parseIngredients(form.ingredients),
        },
      })
      setForm(emptyForm)
      await load()
    } catch (e) {
      setError(toMessage(e))
    }
  }

  async function remove(id: number) {
    try {
      await gql(`mutation ($id: Int!) { deleteRecipe(id: $id) }`, { id })
      await load()
    } catch (e) {
      setError(toMessage(e))
    }
  }

  const field = (key: keyof typeof emptyForm) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }),
  })

  return (
    <main style={{ maxWidth: 720, margin: '0 auto', fontFamily: 'sans-serif' }}>
      <h1>レシピ一覧</h1>

      <section>
        <input placeholder="著者名で絞り込み" value={author} onChange={(e) => setAuthor(e.target.value)} />{' '}
        <input placeholder="タグで絞り込み" value={tag} onChange={(e) => setTag(e.target.value)} />
      </section>

      {error && <p style={{ color: 'crimson' }}>{error}</p>}

      <ul>
        {recipes.map((r) => (
          <li key={r.id} style={{ marginBottom: 16 }}>
            <strong>{r.title}</strong>（{r.minutes}分 / {r.author}）{' '}
            <button onClick={() => remove(r.id)}>削除</button>
            <div>{r.tags.map((t) => `#${t.name}`).join(' ')}</div>
            <div>{r.description}</div>
            <ul>
              {r.ingredients.map((i) => (
                <li key={i.id}>
                  {i.name} {i.amount}
                </li>
              ))}
            </ul>
            <div style={{ whiteSpace: 'pre-wrap' }}>{r.instructions}</div>
          </li>
        ))}
      </ul>

      <h2>レシピを作成</h2>
      <form onSubmit={create} style={{ display: 'grid', gap: 8 }}>
        <input required placeholder="タイトル" {...field('title')} />
        <input placeholder="説明" {...field('description')} />
        <textarea placeholder="手順" {...field('instructions')} />
        <input required type="number" min={0} placeholder="所要時間（分）" {...field('minutes')} />
        <input required placeholder="著者名" {...field('author')} />
        <input placeholder="タグ（カンマ区切り）" {...field('tags')} />
        <textarea placeholder={'材料（1行に「名前:分量」）\n例）じゃがいも:3個'} {...field('ingredients')} />
        <button type="submit">作成</button>
      </form>
    </main>
  )
}
