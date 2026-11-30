import { FormEvent, useEffect, useState } from "react";
import { api, Category, Expense, request, shiftMonth, yen } from "./api";

type MonthProps = { month: string; setMonth: (m: string) => void };

export function MonthPicker({ month, setMonth }: MonthProps) {
  return (
    <div>
      <button onClick={() => setMonth(shiftMonth(month, -1))}>◀ 前月</button>{" "}
      <input type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />{" "}
      <button onClick={() => setMonth(shiftMonth(month, 1))}>翌月 ▶</button>
    </div>
  );
}

const emptyForm = { amount: "", date: "", category_id: "", memo: "" };

export default function Expenses({ month, setMonth }: MonthProps) {
  const [categories, setCategories] = useState<Category[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [filter, setFilter] = useState(""); // category_id（空なら全カテゴリ）
  const [form, setForm] = useState(emptyForm);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const q = new URLSearchParams({ month });
      if (filter) q.set("category_id", filter);
      setExpenses(await api<Expense[]>(`/expenses?${q}`));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  useEffect(() => {
    api<Category[]>("/categories").then(setCategories, (err) => setError(err.message));
  }, []);
  useEffect(() => {
    load();
  }, [month, filter]);

  const categoryName = (id: number) => categories.find((c) => c.id === id)?.name ?? "";

  const startEdit = (e: Expense) => {
    setEditingId(e.id);
    setForm({ amount: String(e.amount), date: e.date, category_id: String(e.category_id), memo: e.memo ?? "" });
  };
  const cancelEdit = () => {
    setEditingId(null);
    setForm(emptyForm);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const body = {
      amount: Number(form.amount),
      date: form.date,
      category_id: Number(form.category_id),
      memo: form.memo || null,
    };
    try {
      if (editingId === null) await api("/expenses", { method: "POST", body });
      else await api(`/expenses/${editingId}`, { method: "PATCH", body });
      cancelEdit();
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const remove = async (id: number) => {
    if (!confirm("この支出を削除しますか？")) return;
    try {
      await api(`/expenses/${id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const downloadCsv = async () => {
    try {
      const res = await request(`/expenses/export?month=${month}`);
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `expenses-${month}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div>
      <h2>支出一覧</h2>
      <MonthPicker month={month} setMonth={setMonth} />

      <form onSubmit={submit}>
        <input
          type="number"
          min={1}
          step={1}
          placeholder="金額"
          value={form.amount}
          onChange={(e) => setForm({ ...form, amount: e.target.value })}
          required
        />
        <input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} required />
        <select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} required>
          <option value="">カテゴリ</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <input placeholder="メモ（任意）" value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
        <button type="submit">{editingId === null ? "追加" : "更新"}</button>
        {editingId !== null && (
          <button type="button" onClick={cancelEdit}>
            キャンセル
          </button>
        )}
      </form>
      {categories.length === 0 && <p>先に「カテゴリ管理」でカテゴリを作成してください。</p>}
      {error && <p className="error">{error}</p>}

      <div style={{ display: "flex", gap: 8, margin: "8px 0" }}>
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">すべてのカテゴリ</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button onClick={downloadCsv}>CSVダウンロード（{month}）</button>
      </div>

      <table>
        <thead>
          <tr>
            <th>日付</th>
            <th>カテゴリ</th>
            <th className="num">金額</th>
            <th>メモ</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {expenses.map((e) => (
            <tr key={e.id}>
              <td>{e.date}</td>
              <td>{categoryName(e.category_id)}</td>
              <td className="num">{yen(e.amount)}</td>
              <td>{e.memo}</td>
              <td>
                <button onClick={() => startEdit(e)}>編集</button> <button onClick={() => remove(e.id)}>削除</button>
              </td>
            </tr>
          ))}
          {expenses.length === 0 && (
            <tr>
              <td colSpan={5}>この月の支出はありません</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
