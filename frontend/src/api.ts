export type Client = { id: number; name: string; address: string; email: string | null }

export type ItemInput = { name: string; quantity: string; unit_price: number; tax_rate: 10 | 8 }
export type Item = ItemInput & { amount: number; tax: number }

export type Invoice = {
  id: number
  kind: 'invoice' | 'quote'
  status: 'draft' | 'issued' | 'paid'
  issue_date: string
  due_date: string | null
  client: Client
  items: Item[]
  subtotal: number
  tax: number
  total: number
}

export const KIND_LABEL = { invoice: '請求書', quote: '見積書' } as const
export const STATUS_LABEL = { draft: '下書き', issued: '発行済', paid: '入金済' } as const

// 印刷時の発行者名。ログイン時の JWT ペイロード（name）から読む（署名検証はサーバーの仕事）
export function issuerName(): string {
  const payload = localStorage.getItem('token')?.split('.')[1]
  if (!payload) return ''
  const bytes = Uint8Array.from(atob(payload.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))
  return JSON.parse(new TextDecoder().decode(bytes)).name ?? ''
}

export const yen =(n: number) => `¥${n.toLocaleString('ja-JP')}`

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const token = localStorage.getItem('token')
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401 && token) {
    // トークン期限切れ等。ログイン画面に戻す
    localStorage.removeItem('token')
    location.reload()
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    const detail = data?.detail
    const msg = Array.isArray(detail)
      ? detail.map((d: { loc: unknown[]; msg: string }) => `${d.loc.slice(1).join('.')}: ${d.msg}`).join('\n')
      : detail
    throw new Error(msg || `${res.status} ${res.statusText}`)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}
