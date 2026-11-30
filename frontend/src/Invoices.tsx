import { useEffect, useState, type FormEvent } from 'react'
import { api, issuerName, KIND_LABEL, STATUS_LABEL, yen, type Client, type Invoice } from './api'
import type { View } from './App'

type Go = (v: View) => void
type Row = { name: string; quantity: string; unit_price: string; tax_rate: 10 | 8 }

const EMPTY_ROW: Row = { name: '', quantity: '1', unit_price: '', tax_rate: 10 }
const today = () => new Date().toLocaleDateString('sv-SE') // YYYY-MM-DD（ローカル日付）

export function InvoiceList({ go }: { go: Go }) {
  const [invoices, setInvoices] = useState<Invoice[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Invoice[]>('/invoices').then(setInvoices).catch((e) => setError(e.message))
  }, [])

  return (
    <>
      <h1>請求書・見積書</h1>
      <button onClick={() => go({ name: 'invoiceForm' })}>新規作成</button>
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>No.</th>
            <th>種別</th>
            <th>取引先</th>
            <th>発行日</th>
            <th>支払期限</th>
            <th>状態</th>
            <th className="num">合計（税込）</th>
          </tr>
        </thead>
        <tbody>
          {invoices?.map((inv) => (
            <tr key={inv.id} className="clickable" onClick={() => go({ name: 'invoiceDetail', id: inv.id })}>
              <td>{inv.id}</td>
              <td>{KIND_LABEL[inv.kind]}</td>
              <td>{inv.client.name}</td>
              <td>{inv.issue_date}</td>
              <td>{inv.due_date ?? '-'}</td>
              <td>{STATUS_LABEL[inv.status]}</td>
              <td className="num">{yen(inv.total)}</td>
            </tr>
          ))}
          {invoices?.length === 0 && (
            <tr>
              <td colSpan={7}>まだありません。「新規作成」から作成してください</td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  )
}

export function InvoiceForm({ id, go }: { id?: number; go: Go }) {
  const [clients, setClients] = useState<Client[]>([])
  const [head, setHead] = useState({
    client_id: '',
    kind: 'invoice' as Invoice['kind'],
    status: 'draft' as Invoice['status'],
    issue_date: today(),
    due_date: '',
  })
  const [rows, setRows] = useState<Row[]>([EMPTY_ROW])
  const [error, setError] = useState('')

  useEffect(() => {
    api<Client[]>('/clients').then(setClients).catch((e) => setError(e.message))
    if (id)
      api<Invoice>(`/invoices/${id}`)
        .then((inv) => {
          setHead({
            client_id: String(inv.client.id),
            kind: inv.kind,
            status: inv.status,
            issue_date: inv.issue_date,
            due_date: inv.due_date ?? '',
          })
          setRows(inv.items.map((i) => ({ name: i.name, quantity: i.quantity, unit_price: String(i.unit_price), tax_rate: i.tax_rate })))
        })
        .catch((e) => setError(e.message))
  }, [id])

  const setRow = (n: number, patch: Partial<Row>) => setRows(rows.map((r, i) => (i === n ? { ...r, ...patch } : r)))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    // 合計は送らない（サーバーが計算する）。数量は文字列のまま送り Decimal で受けさせる
    const body = {
      ...head,
      client_id: Number(head.client_id),
      due_date: head.due_date || null,
      items: rows.map((r) => ({ ...r, unit_price: Number(r.unit_price) })),
    }
    try {
      const saved = id
        ? await api<Invoice>(`/invoices/${id}`, 'PATCH', body)
        : await api<Invoice>('/invoices', 'POST', body)
      go({ name: 'invoiceDetail', id: saved.id })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <>
      <h1>{id ? `No.${id} を編集` : '請求書・見積書を作成'}</h1>
      {clients.length === 0 && !id && <p>先に「取引先」画面で取引先を登録してください。</p>}
      <form onSubmit={submit} className="card">
        <div className="row">
          <label>
            種別
            <select value={head.kind} onChange={(e) => setHead({ ...head, kind: e.target.value as Invoice['kind'] })}>
              <option value="invoice">請求書</option>
              <option value="quote">見積書</option>
            </select>
          </label>
          <label>
            取引先
            <select required value={head.client_id} onChange={(e) => setHead({ ...head, client_id: e.target.value })}>
              <option value="">選択してください</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            状態
            <select value={head.status} onChange={(e) => setHead({ ...head, status: e.target.value as Invoice['status'] })}>
              {Object.entries(STATUS_LABEL).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            発行日
            <input type="date" required value={head.issue_date} onChange={(e) => setHead({ ...head, issue_date: e.target.value })} />
          </label>
          <label>
            支払期限（任意）
            <input type="date" value={head.due_date} onChange={(e) => setHead({ ...head, due_date: e.target.value })} />
          </label>
        </div>

        <table>
          <thead>
            <tr>
              <th>品名</th>
              <th>数量</th>
              <th>単価（円・税抜）</th>
              <th>税率</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, n) => (
              <tr key={n}>
                <td>
                  <input required value={r.name} onChange={(e) => setRow(n, { name: e.target.value })} />
                </td>
                <td>
                  <input type="number" required min="0.01" step="0.01" value={r.quantity} onChange={(e) => setRow(n, { quantity: e.target.value })} />
                </td>
                <td>
                  <input type="number" required min="0" step="1" value={r.unit_price} onChange={(e) => setRow(n, { unit_price: e.target.value })} />
                </td>
                <td>
                  <select value={r.tax_rate} onChange={(e) => setRow(n, { tax_rate: Number(e.target.value) as 10 | 8 })}>
                    <option value={10}>10%</option>
                    <option value={8}>8%（軽減）</option>
                  </select>
                </td>
                <td>
                  <button type="button" disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, i) => i !== n))}>
                    削除
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <button type="button" onClick={() => setRows([...rows, EMPTY_ROW])}>
          行を追加
        </button>
        <p className="hint">小計・消費税・合計は保存時にサーバーで計算されます（税額は行ごとに切り捨て）。</p>
        {error && <p className="error">{error}</p>}
        <button type="submit">保存</button>
        <button type="button" onClick={() => go(id ? { name: 'invoiceDetail', id } : { name: 'invoices' })}>
          キャンセル
        </button>
      </form>
    </>
  )
}

export function InvoiceDetail({ id, go }: { id: number; go: Go }) {
  const [inv, setInv] = useState<Invoice | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<Invoice>(`/invoices/${id}`).then(setInv).catch((e) => setError(e.message))
  }, [id])

  const remove = async () => {
    if (!confirm(`No.${id} を削除しますか？`)) return
    try {
      await api(`/invoices/${id}`, 'DELETE')
      go({ name: 'invoices' })
    } catch (err) {
      setError((err as Error).message)
    }
  }

  if (error) return <p className="error">{error}</p>
  if (!inv) return <p>読み込み中…</p>

  const label = KIND_LABEL[inv.kind]
  return (
    <>
      <div className="no-print toolbar">
        <button onClick={() => go({ name: 'invoices' })}>一覧へ戻る</button>
        <button onClick={() => go({ name: 'invoiceForm', id })}>編集</button>
        <button onClick={() => window.print()}>印刷 / PDF保存</button>
        <button onClick={remove}>削除</button>
        <span>状態：{STATUS_LABEL[inv.status]}</span>
      </div>

      <article className="sheet">
        <h1 className="sheet-title">{label}</h1>
        <div className="sheet-head">
          <div>
            <p className="to">{inv.client.name}</p>
            <p>{inv.client.address}</p>
          </div>
          <div className="meta">
            <p>No. {inv.id}</p>
            <p>発行日：{inv.issue_date}</p>
            {inv.due_date && <p>支払期限：{inv.due_date}</p>}
            <p className="issuer">{issuerName()}</p>
          </div>
        </div>
        <p className="grand">
          {inv.kind === 'invoice' ? 'ご請求金額' : 'お見積金額'}　<strong>{yen(inv.total)}</strong>（税込）
        </p>
        <table>
          <thead>
            <tr>
              <th>品名</th>
              <th className="num">数量</th>
              <th className="num">単価</th>
              <th className="num">税率</th>
              <th className="num">金額（税抜）</th>
              <th className="num">消費税</th>
            </tr>
          </thead>
          <tbody>
            {inv.items.map((it, n) => (
              <tr key={n}>
                <td>{it.name}</td>
                <td className="num">{Number(it.quantity)}</td>
                <td className="num">{yen(it.unit_price)}</td>
                <td className="num">{it.tax_rate}%{it.tax_rate === 8 && '※'}</td>
                <td className="num">{yen(it.amount)}</td>
                <td className="num">{yen(it.tax)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <table className="totals">
          <tbody>
            <tr>
              <th>小計</th>
              <td className="num">{yen(inv.subtotal)}</td>
            </tr>
            <tr>
              <th>消費税</th>
              <td className="num">{yen(inv.tax)}</td>
            </tr>
            <tr>
              <th>合計</th>
              <td className="num">{yen(inv.total)}</td>
            </tr>
          </tbody>
        </table>
        {inv.items.some((it) => it.tax_rate === 8) && <p className="note">※は軽減税率（8%）対象</p>}
      </article>
    </>
  )
}
