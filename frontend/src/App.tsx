import { FormEvent, useEffect, useState } from "react";
import { api, Cart, Order, Product, yen } from "./api";

type Screen = "products" | "cart" | "orders" | "login";

export default function App() {
  const [loggedIn, setLoggedIn] = useState(!!localStorage.getItem("token"));
  const [screen, setScreen] = useState<Screen>("products");

  const logout = () => {
    localStorage.removeItem("token");
    setLoggedIn(false);
    setScreen("products");
  };

  return (
    <>
      <h1>Shop</h1>
      <nav>
        <button onClick={() => setScreen("products")}>商品一覧</button>
        {loggedIn ? (
          <>
            <button onClick={() => setScreen("cart")}>カート</button>
            <button onClick={() => setScreen("orders")}>注文履歴</button>
            <button onClick={logout}>ログアウト</button>
          </>
        ) : (
          <button onClick={() => setScreen("login")}>ログイン / 登録</button>
        )}
      </nav>
      <hr />
      {screen === "login" && (
        <Login
          onDone={() => {
            setLoggedIn(true);
            setScreen("products");
          }}
        />
      )}
      {screen === "products" && <Products loggedIn={loggedIn} onNeedLogin={() => setScreen("login")} />}
      {screen === "cart" && <CartView onOrdered={() => setScreen("orders")} />}
      {screen === "orders" && <Orders />}
    </>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      if (mode === "register") await api("/auth/register", "POST", { email, name, password });
      const { access_token } = await api<{ access_token: string }>("/auth/login", "POST", { email, password });
      localStorage.setItem("token", access_token);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <form onSubmit={submit}>
      <h2>{mode === "login" ? "ログイン" : "ユーザー登録"}</h2>
      <p>
        <input placeholder="メールアドレス" value={email} onChange={(e) => setEmail(e.target.value)} />
      </p>
      {mode === "register" && (
        <p>
          <input placeholder="名前" value={name} onChange={(e) => setName(e.target.value)} />
        </p>
      )}
      <p>
        <input
          type="password"
          placeholder="パスワード（8文字以上）"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </p>
      <button type="submit">{mode === "login" ? "ログイン" : "登録してログイン"}</button>{" "}
      <button type="button" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "新規登録へ" : "ログインへ"}
      </button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

function Products({ loggedIn, onNeedLogin }: { loggedIn: boolean; onNeedLogin: () => void }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [quantities, setQuantities] = useState<Record<number, number>>({});
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [form, setForm] = useState({ name: "", description: "", price: "", stock: "" });

  const load = () => api<Product[]>("/products").then(setProducts).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const addToCart = async (p: Product) => {
    if (!loggedIn) return onNeedLogin();
    setError("");
    try {
      await api("/cart/items", "POST", { product_id: p.id, quantity: quantities[p.id] ?? 1 });
      setMessage(`「${p.name}」をカートに追加しました`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const createProduct = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api("/products", "POST", {
        name: form.name,
        description: form.description,
        price: Number(form.price),
        stock: Number(form.stock),
      });
      setForm({ name: "", description: "", price: "", stock: "" });
      setMessage("商品を登録しました");
      load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <>
      <h2>商品一覧</h2>
      {message && <p className="notice">{message}</p>}
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>商品名</th>
            <th>説明</th>
            <th>価格</th>
            <th>在庫</th>
            <th>数量</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {products.map((p) => (
            <tr key={p.id}>
              <td>{p.name}</td>
              <td>{p.description}</td>
              <td>{yen(p.price)}</td>
              <td>{p.stock}</td>
              <td>
                <input
                  type="number"
                  min={1}
                  style={{ width: 60 }}
                  value={quantities[p.id] ?? 1}
                  onChange={(e) => setQuantities({ ...quantities, [p.id]: Number(e.target.value) })}
                />
              </td>
              <td>
                <button onClick={() => addToCart(p)}>カートに追加</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {products.length === 0 && <p>商品がまだありません</p>}

      {loggedIn && (
        <form onSubmit={createProduct}>
          <h3>商品を登録</h3>
          <input placeholder="商品名" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />{" "}
          <input
            placeholder="説明"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />{" "}
          <input
            type="number"
            placeholder="価格（円）"
            value={form.price}
            onChange={(e) => setForm({ ...form, price: e.target.value })}
          />{" "}
          <input
            type="number"
            placeholder="在庫数"
            value={form.stock}
            onChange={(e) => setForm({ ...form, stock: e.target.value })}
          />{" "}
          <button type="submit">登録</button>
        </form>
      )}
    </>
  );
}

function CartView({ onOrdered }: { onOrdered: () => void }) {
  const [cart, setCart] = useState<Cart | null>(null);
  const [error, setError] = useState("");

  const run = async (p: Promise<Cart>) => {
    setError("");
    try {
      setCart(await p);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => {
    run(api<Cart>("/cart"));
  }, []);

  const placeOrder = async () => {
    setError("");
    try {
      await api<Order>("/orders", "POST");
      onOrdered();
    } catch (e) {
      setError((e as Error).message); // 在庫不足（409）の理由もここに表示される
    }
  };

  if (!cart) return <>{error && <p className="error">{error}</p>}</>;
  return (
    <>
      <h2>カート</h2>
      {error && <p className="error">{error}</p>}
      {cart.items.length === 0 ? (
        <p>カートは空です</p>
      ) : (
        <>
          <table>
            <thead>
              <tr>
                <th>商品名</th>
                <th>単価</th>
                <th>数量</th>
                <th>小計</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {cart.items.map((i) => (
                <tr key={i.product_id}>
                  <td>{i.name}</td>
                  <td>{yen(i.price)}</td>
                  <td>
                    <input
                      type="number"
                      min={0}
                      style={{ width: 60 }}
                      defaultValue={i.quantity}
                      onBlur={(e) => {
                        const q = Number(e.target.value);
                        if (q !== i.quantity) run(api<Cart>(`/cart/items/${i.product_id}`, "PATCH", { quantity: q }));
                      }}
                    />
                  </td>
                  <td>{yen(i.subtotal)}</td>
                  <td>
                    <button onClick={() => run(api<Cart>(`/cart/items/${i.product_id}`, "DELETE"))}>削除</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <strong>合計 {yen(cart.total)}</strong>
          </p>
          <button onClick={placeOrder}>注文を確定する</button>
        </>
      )}
    </>
  );
}

const STATUS_LABEL: Record<Order["status"], string> = {
  pending: "受付済み",
  shipped: "発送済み",
  completed: "完了",
};

function Orders() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Order[]>("/orders").then(setOrders).catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <h2>注文履歴</h2>
      {error && <p className="error">{error}</p>}
      {orders.length === 0 && !error && <p>注文はまだありません</p>}
      {orders.map((o) => (
        <section key={o.id}>
          <h3>
            注文 #{o.id}（{STATUS_LABEL[o.status]}） {o.created_at.slice(0, 16).replace("T", " ")}（UTC）
          </h3>
          <table>
            <thead>
              <tr>
                <th>商品名</th>
                <th>単価（注文時）</th>
                <th>数量</th>
                <th>小計</th>
              </tr>
            </thead>
            <tbody>
              {o.items.map((i) => (
                <tr key={i.product_id}>
                  <td>{i.product_name}</td>
                  <td>{yen(i.unit_price)}</td>
                  <td>{i.quantity}</td>
                  <td>{yen(i.subtotal)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <strong>合計 {yen(o.total_amount)}</strong>
          </p>
        </section>
      ))}
    </>
  );
}
