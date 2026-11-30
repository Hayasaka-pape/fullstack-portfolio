def test_add_same_product_accumulates_quantity(client, login, make_product):
    headers = login()
    p = make_product(headers, price=300)

    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 2}, headers=headers)
    r = client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 3}, headers=headers)
    assert r.status_code == 200
    cart = r.json()
    assert len(cart["items"]) == 1  # 既存行に加算され、行は増えない
    assert cart["items"][0]["quantity"] == 5
    assert cart["items"][0]["subtotal"] == 1500
    assert cart["total"] == 1500


def test_cart_shows_subtotals_and_total(client, login, make_product):
    headers = login()
    a = make_product(headers, name="A", price=100)
    b = make_product(headers, name="B", price=250)
    client.post("/api/cart/items", json={"product_id": a["id"], "quantity": 3}, headers=headers)
    client.post("/api/cart/items", json={"product_id": b["id"], "quantity": 2}, headers=headers)

    cart = client.get("/api/cart", headers=headers).json()
    assert [(i["name"], i["subtotal"]) for i in cart["items"]] == [("A", 300), ("B", 500)]
    assert cart["total"] == 800


def test_update_quantity(client, login, make_product):
    headers = login()
    p = make_product(headers, price=100)
    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 1}, headers=headers)

    r = client.patch(f"/api/cart/items/{p['id']}", json={"quantity": 4}, headers=headers)
    assert r.status_code == 200
    assert r.json()["items"][0]["quantity"] == 4
    assert r.json()["total"] == 400


def test_update_quantity_zero_removes_row(client, login, make_product):
    headers = login()
    p = make_product(headers)
    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 1}, headers=headers)

    r = client.patch(f"/api/cart/items/{p['id']}", json={"quantity": 0}, headers=headers)
    assert r.status_code == 200
    assert r.json() == {"items": [], "total": 0}


def test_delete_row(client, login, make_product):
    headers = login()
    p = make_product(headers)
    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 1}, headers=headers)

    r = client.delete(f"/api/cart/items/{p['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["items"] == []
    assert client.delete(f"/api/cart/items/{p['id']}", headers=headers).status_code == 404


def test_cart_errors(client, login, make_product):
    headers = login()
    p = make_product(headers)
    r = client.post("/api/cart/items", json={"product_id": 999, "quantity": 1}, headers=headers)
    assert r.status_code == 404
    r = client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 0}, headers=headers)
    assert r.status_code == 422
    r = client.patch(f"/api/cart/items/{p['id']}", json={"quantity": 1}, headers=headers)
    assert r.status_code == 404  # カートに無い行


def test_add_accumulated_quantity_over_limit_is_422(client, login, make_product):
    headers = login()
    p = make_product(headers)
    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 10_000}, headers=headers)

    r = client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 1}, headers=headers)
    assert r.status_code == 422
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 10_000


def test_cart_is_per_user(client, login, make_product):
    alice = login("alice@example.com")
    bob = login("bob@example.com")
    p = make_product(alice)
    client.post("/api/cart/items", json={"product_id": p["id"], "quantity": 1}, headers=alice)

    assert client.get("/api/cart", headers=bob).json()["items"] == []
