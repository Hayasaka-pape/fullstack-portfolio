import jwt
from conftest import make_user

from app import main

ITEMS = [{"name": "ロゴ制作", "quantity": 1, "unit_price": 30000, "tax_rate": 10}]


def make_invoice(client, auth, client_id, items=ITEMS, **extra):
    body = {"client_id": client_id, "kind": "invoice", "issue_date": "2026-11-30", "items": items, **extra}
    r = client.post("/api/invoices", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# --- 認証 ---
def test_register_and_login(client):
    r = client.post("/api/auth/register", json={"email": "A@Example.com", "name": "Taro", "password": "password123"})
    assert r.status_code == 201
    assert r.json()["email"] == "a@example.com"
    assert "password_hash" not in r.json()
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    claims = jwt.decode(r.json()["access_token"], main.JWT_SECRET, algorithms=["HS256"])
    assert claims["name"] == "Taro"


def test_register_duplicate_email(client):
    make_user(client)
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "X", "password": "password123"})
    assert r.status_code == 409


def test_login_wrong_password(client):
    make_user(client)
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrongpass1"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_requires_token(client):
    assert client.get("/api/clients").status_code == 401
    assert client.get("/api/invoices", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_password_is_hashed(client):
    from app.db import SessionLocal, User

    make_user(client)
    with SessionLocal() as db:
        user = db.query(User).one()
    assert "password123" not in user.password_hash
    assert user.password_hash.startswith("pbkdf2_sha256$")


# --- 取引先 CRUD ---
def test_client_crud(client, auth):
    r = client.post("/api/clients", json={"name": "山田花子", "address": "大阪府", "email": "h@example.com"}, headers=auth)
    assert r.status_code == 201
    cid = r.json()["id"]

    r = client.get("/api/clients", headers=auth)
    assert [c["name"] for c in r.json()] == ["山田花子"]

    r = client.patch(f"/api/clients/{cid}", json={"address": "京都府", "email": None}, headers=auth)
    assert r.status_code == 200
    assert r.json() == {**r.json(), "name": "山田花子", "address": "京都府", "email": None}

    assert client.get(f"/api/clients/{cid}", headers=auth).json()["address"] == "京都府"
    assert client.delete(f"/api/clients/{cid}", headers=auth).status_code == 204
    assert client.get(f"/api/clients/{cid}", headers=auth).status_code == 404


def test_client_validation(client, auth):
    assert client.post("/api/clients", json={"name": "", "address": "x"}, headers=auth).status_code == 422
    assert client.post("/api/clients", json={"name": "x"}, headers=auth).status_code == 422


def test_client_patch_rejects_null_required_field(client, auth, client_id):
    r = client.patch(f"/api/clients/{client_id}", json={"name": None}, headers=auth)
    assert r.status_code == 422


def test_client_with_invoices_cannot_be_deleted(client, auth, client_id):
    make_invoice(client, auth, client_id)
    r = client.delete(f"/api/clients/{client_id}", headers=auth)
    assert r.status_code == 409


# --- 請求書 CRUD ---
def test_invoice_crud(client, auth, client_id):
    inv = make_invoice(client, auth, client_id, kind="quote", due_date="2026-12-31")
    assert inv["kind"] == "quote"
    assert inv["status"] == "draft"
    assert inv["due_date"] == "2026-12-31"
    assert inv["client"]["name"] == "株式会社サンプル"
    assert (inv["subtotal"], inv["tax"], inv["total"]) == (30000, 3000, 33000)

    r = client.get("/api/invoices", headers=auth)
    assert [i["id"] for i in r.json()] == [inv["id"]]
    assert r.json()[0]["total"] == 33000

    new_items = [
        {"name": "修正作業", "quantity": 2, "unit_price": 5000, "tax_rate": 10},
        {"name": "資料", "quantity": 1, "unit_price": 1000, "tax_rate": 8},
    ]
    r = client.patch(
        f"/api/invoices/{inv['id']}",
        json={"status": "issued", "kind": "invoice", "due_date": None, "items": new_items},
        headers=auth,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "issued" and body["kind"] == "invoice" and body["due_date"] is None
    assert [i["name"] for i in body["items"]] == ["修正作業", "資料"]
    assert (body["subtotal"], body["tax"], body["total"]) == (11000, 1080, 12080)

    # items を省略した PATCH は品目を変えない
    r = client.patch(f"/api/invoices/{inv['id']}", json={"status": "paid"}, headers=auth)
    assert r.json()["status"] == "paid" and len(r.json()["items"]) == 2

    assert client.get(f"/api/invoices/{inv['id']}", headers=auth).json()["total"] == 12080
    assert client.delete(f"/api/invoices/{inv['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/invoices/{inv['id']}", headers=auth).status_code == 404
    assert client.get("/api/invoices", headers=auth).json() == []


def test_invoice_validation(client, auth, client_id):
    base = {"client_id": client_id, "kind": "invoice", "issue_date": "2026-11-30"}
    bad = [
        {**base, "items": []},
        {**base, "items": [{**ITEMS[0], "tax_rate": 5}]},
        {**base, "items": [{**ITEMS[0], "quantity": 0}]},
        {**base, "items": [{**ITEMS[0], "unit_price": -1}]},
        {**base, "kind": "receipt", "items": ITEMS},
        {**base, "status": "void", "items": ITEMS},
    ]
    for body in bad:
        assert client.post("/api/invoices", json=body, headers=auth).status_code == 422, body


def test_invoice_patch_rejects_null_issue_date(client, auth, client_id):
    inv = make_invoice(client, auth, client_id)
    r = client.patch(f"/api/invoices/{inv['id']}", json={"issue_date": None}, headers=auth)
    assert r.status_code == 422


def test_invoice_unknown_client(client, auth):
    body = {"client_id": 999, "kind": "invoice", "issue_date": "2026-11-30", "items": ITEMS}
    assert client.post("/api/invoices", json=body, headers=auth).status_code == 404


# --- 税計算 ---
def test_tax_mixed_rates_with_floor(client, auth, client_id):
    items = [
        {"name": "A", "quantity": 1, "unit_price": 999, "tax_rate": 10},  # 999, 税 99.9 → 99
        {"name": "B", "quantity": 3, "unit_price": 333, "tax_rate": 8},  # 999, 税 79.92 → 79
        {"name": "C", "quantity": "1.5", "unit_price": 1001, "tax_rate": 10},  # 1501.5 → 1501, 税 150.1 → 150
    ]
    inv = make_invoice(client, auth, client_id, items=items)
    assert [(i["amount"], i["tax"]) for i in inv["items"]] == [(999, 99), (999, 79), (1501, 150)]
    assert inv["subtotal"] == 3499
    assert inv["tax"] == 328
    assert inv["total"] == 3827
    assert inv["items"][2]["quantity"] == "1.50"  # Decimal は文字列で返し精度を落とさない


def test_tax_is_floored_per_line_not_on_total(client, auth, client_id):
    # 15円×10% を2行：行ごと切り捨てなら 1+1=2円（合算後に計算すると 3円になる）
    items = [{"name": n, "quantity": 1, "unit_price": 15, "tax_rate": 10} for n in ("x", "y")]
    inv = make_invoice(client, auth, client_id, items=items)
    assert (inv["subtotal"], inv["tax"], inv["total"]) == (30, 2, 32)


def test_client_supplied_totals_are_ignored(client, auth, client_id):
    inv = make_invoice(client, auth, client_id, subtotal=1, tax=1, total=1)
    assert inv["total"] == 33000


def test_decimal_has_no_float_error(client, auth, client_id):
    # float だと 0.29*100 = 28.999... / 1.15*100 = 114.999... となり、切り捨てで 1 円ずれる
    items = [{"name": "z", "quantity": "0.29", "unit_price": 100, "tax_rate": 10},
             {"name": "w", "quantity": "1.15", "unit_price": 100, "tax_rate": 10}]
    inv = make_invoice(client, auth, client_id, items=items)
    assert [i["amount"] for i in inv["items"]] == [29, 115]


# --- 他人のデータは 404 で隠す ---
def test_other_users_data_is_hidden(client, auth, client_id):
    inv = make_invoice(client, auth, client_id)
    other = make_user(client, "b@example.com")

    assert client.get("/api/clients", headers=other).json() == []
    assert client.get("/api/invoices", headers=other).json() == []
    for method, url, body in [
        ("GET", f"/api/clients/{client_id}", None),
        ("PATCH", f"/api/clients/{client_id}", {"name": "乗っ取り"}),
        ("DELETE", f"/api/clients/{client_id}", None),
        ("GET", f"/api/invoices/{inv['id']}", None),
        ("PATCH", f"/api/invoices/{inv['id']}", {"status": "paid"}),
        ("DELETE", f"/api/invoices/{inv['id']}", None),
    ]:
        r = client.request(method, url, json=body, headers=other)
        assert r.status_code == 404, (method, url)

    # 他人の取引先を指定して請求書を作る／付け替えることもできない
    other_body = {"client_id": client_id, "kind": "invoice", "issue_date": "2026-11-30", "items": ITEMS}
    assert client.post("/api/invoices", json=other_body, headers=other).status_code == 404
    r = client.post("/api/clients", json={"name": "B社", "address": "福岡"}, headers=other)
    other_inv = make_invoice(client, other, r.json()["id"])
    r = client.patch(f"/api/invoices/{other_inv['id']}", json={"client_id": client_id}, headers=other)
    assert r.status_code == 404

    # 本人のデータは無傷
    assert client.get(f"/api/invoices/{inv['id']}", headers=auth).json()["status"] == "draft"
    assert client.get(f"/api/clients/{client_id}", headers=auth).json()["name"] == "株式会社サンプル"
