import pytest

from app.models import Product


def _add(client, headers, product_id, quantity):
    r = client.post(
        "/api/cart/items", json={"product_id": product_id, "quantity": quantity}, headers=headers
    )
    assert r.status_code == 200, r.text


def _stock(client, product_id):
    return client.get(f"/api/products/{product_id}").json()["stock"]


def _place(client, headers):
    r = client.post("/api/orders", headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_place_order_decreases_stock_and_empties_cart(client, login, make_product):
    headers = login()
    a = make_product(headers, name="A", price=100, stock=10)
    b = make_product(headers, name="B", price=250, stock=5)
    _add(client, headers, a["id"], 3)
    _add(client, headers, b["id"], 2)

    order = _place(client, headers)

    assert order["status"] == "pending"
    assert order["total_amount"] == 100 * 3 + 250 * 2
    assert [(i["product_id"], i["quantity"], i["unit_price"]) for i in order["items"]] == [
        (a["id"], 3, 100),
        (b["id"], 2, 250),
    ]
    assert _stock(client, a["id"]) == 7
    assert _stock(client, b["id"]) == 3
    assert client.get("/api/cart", headers=headers).json() == {"items": [], "total": 0}


def test_order_exactly_all_stock_succeeds(client, login, make_product):
    headers = login()
    p = make_product(headers, stock=2)
    _add(client, headers, p["id"], 2)

    _place(client, headers)
    assert _stock(client, p["id"]) == 0


def test_insufficient_stock_rolls_back_whole_order(client, login, make_product):
    headers = login()
    # A は在庫十分、B が不足。A の減算が先に実行された後に B で失敗するケース
    a = make_product(headers, name="A", price=100, stock=10)
    b = make_product(headers, name="B", price=200, stock=1)
    _add(client, headers, a["id"], 3)
    _add(client, headers, b["id"], 2)
    cart_before = client.get("/api/cart", headers=headers).json()

    r = client.post("/api/orders", headers=headers)

    assert r.status_code == 409
    assert "B" in r.json()["detail"]
    assert _stock(client, a["id"]) == 10  # 先に減算された A も元に戻っている
    assert _stock(client, b["id"]) == 1
    assert client.get("/api/cart", headers=headers).json() == cart_before
    assert client.get("/api/orders", headers=headers).json() == []


def test_empty_cart_order_is_422(client, login):
    headers = login()
    r = client.post("/api/orders", headers=headers)
    assert r.status_code == 422


def test_order_amount_unchanged_after_price_change(client, login, make_product, db_session_factory):
    headers = login()
    p = make_product(headers, price=1000, stock=10)
    _add(client, headers, p["id"], 2)
    order = _place(client, headers)

    # 価格変更 API は仕様に無いため DB を直接更新する
    with db_session_factory() as db:
        db.get(Product, p["id"]).price = 5000
        db.commit()
    assert client.get(f"/api/products/{p['id']}").json()["price"] == 5000

    detail = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert detail["total_amount"] == 2000
    assert detail["items"][0]["unit_price"] == 1000
    assert detail["items"][0]["subtotal"] == 2000
    listed = client.get("/api/orders", headers=headers).json()
    assert listed[0]["total_amount"] == 2000


def test_order_history_list_and_detail(client, login, make_product):
    headers = login()
    p = make_product(headers, price=100)
    _add(client, headers, p["id"], 1)
    first = _place(client, headers)
    _add(client, headers, p["id"], 2)
    second = _place(client, headers)

    listed = client.get("/api/orders", headers=headers).json()
    assert [o["id"] for o in listed] == [second["id"], first["id"]]  # 新しい順
    detail = client.get(f"/api/orders/{first['id']}", headers=headers).json()
    assert detail["items"][0]["product_name"] == "商品"
    assert detail["total_amount"] == 100


def test_cannot_see_other_users_orders(client, login, make_product):
    alice = login("alice@example.com")
    bob = login("bob@example.com")
    p = make_product(alice)
    _add(client, alice, p["id"], 1)
    order = _place(client, alice)

    assert client.get("/api/orders", headers=bob).json() == []
    assert client.get(f"/api/orders/{order['id']}", headers=bob).status_code == 404
    assert client.get("/api/orders/999", headers=alice).status_code == 404


def test_status_valid_transitions(client, login, make_product):
    headers = login()
    p = make_product(headers)
    _add(client, headers, p["id"], 1)
    order = _place(client, headers)
    url = f"/api/orders/{order['id']}/status"

    r = client.patch(url, json={"status": "shipped"}, headers=headers)
    assert r.status_code == 200 and r.json()["status"] == "shipped"
    r = client.patch(url, json={"status": "completed"}, headers=headers)
    assert r.status_code == 200 and r.json()["status"] == "completed"


@pytest.mark.parametrize(
    ("path", "target"),
    [
        ([], "completed"),  # pending → completed（飛び越し）
        ([], "pending"),  # pending → pending（同一）
        (["shipped"], "pending"),  # shipped → pending（逆戻り）
        (["shipped", "completed"], "shipped"),  # completed → shipped（逆戻り）
        (["shipped", "completed"], "completed"),  # completed は終端
        ([], "cancelled"),  # 定義外の値
    ],
)
def test_status_invalid_transitions_are_422(client, login, make_product, path, target):
    headers = login()
    p = make_product(headers)
    _add(client, headers, p["id"], 1)
    order = _place(client, headers)
    url = f"/api/orders/{order['id']}/status"
    for s in path:
        assert client.patch(url, json={"status": s}, headers=headers).status_code == 200

    r = client.patch(url, json={"status": target}, headers=headers)

    assert r.status_code == 422
    assert client.get(f"/api/orders/{order['id']}", headers=headers).json()["status"] == (
        path[-1] if path else "pending"
    )


def test_status_update_on_other_users_order_does_not_leak_contents(client, login, make_product):
    alice = login("alice@example.com")
    bob = login("bob@example.com")
    p = make_product(alice)
    _add(client, alice, p["id"], 1)
    order = _place(client, alice)

    r = client.patch(f"/api/orders/{order['id']}/status", json={"status": "shipped"}, headers=bob)

    assert r.status_code == 200  # 仕様上、ログイン済みなら誰でも変更できる
    assert r.json() == {"id": order["id"], "status": "shipped"}  # 明細・合計は返らない


def test_status_update_requires_login_and_existing_order(client, login):
    headers = login()
    assert client.patch("/api/orders/1/status", json={"status": "shipped"}).status_code == 401
    r = client.patch("/api/orders/999/status", json={"status": "shipped"}, headers=headers)
    assert r.status_code == 404
