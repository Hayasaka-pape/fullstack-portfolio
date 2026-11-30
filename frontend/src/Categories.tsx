import { FormEvent, useEffect, useState } from "react";
import { api, Category } from "./api";

export default function Categories() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const load = () => api<Category[]>("/categories").then(setCategories, (err) => setError(err.message));
  useEffect(() => {
    load();
  }, []);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api("/categories", { method: "POST", body: { name } });
      setName("");
      load();
    } catch (err) {
      setError((err as Error).message); // 重複は 409
    }
  };

  const remove = async (c: Category) => {
    if (!confirm(`カテゴリ「${c.name}」を削除しますか？`)) return;
    setError("");
    try {
      await api(`/categories/${c.id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError((err as Error).message); // 支出が紐づいていると 409
    }
  };

  return (
    <div>
      <h2>カテゴリ管理</h2>
      <form onSubmit={add}>
        <input placeholder="カテゴリ名" value={name} onChange={(e) => setName(e.target.value)} maxLength={50} required />
        <button type="submit">追加</button>
      </form>
      {error && <p className="error">{error}</p>}
      <table>
        <tbody>
          {categories.map((c) => (
            <tr key={c.id}>
              <td>{c.name}</td>
              <td style={{ textAlign: "right" }}>
                <button onClick={() => remove(c)}>削除</button>
              </td>
            </tr>
          ))}
          {categories.length === 0 && (
            <tr>
              <td>カテゴリがありません</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
