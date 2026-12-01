type Cycle = 'monthly' | 'yearly'

export type SubscriptionInput = {
  name: string
  amount: number
  cycle: Cycle
  next_renewal_on: string
  memo: string | null
}

export type Subscription = SubscriptionInput & { id: number }

export type SubscriptionList = {
  items: Subscription[]
  summary: { monthly_equivalent_total: number; annual_total: number }
}

export async function api<T>(path: string, token: string | null, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 204) return undefined as T
  const data = await res.json()
  if (!res.ok) {
    const detail = data.detail
    const error = new Error(Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join(' / ') : detail)
    ;(error as unknown as { status: number }).status = res.status
    throw error
  }
  return data as T
}
