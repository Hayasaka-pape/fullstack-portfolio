from app.models import User


def test_register_and_login_returns_token(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "name": "A", "password": "password123"},
    )
    assert r.status_code == 201
    assert r.json() == {"id": 1, "email": "a@example.com", "name": "A"}

    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["access_token"]


def test_password_is_hashed(client, login, db_session_factory):
    login("a@example.com", "password123")
    with db_session_factory() as db:
        user = db.query(User).one()
    assert user.password_hash != "password123"
    assert user.password_hash.startswith("pbkdf2_sha256$")


def test_register_duplicate_email_is_409(client, login):
    login("a@example.com")
    r = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "name": "B", "password": "password123"},
    )
    assert r.status_code == 409


def test_login_wrong_password_is_401(client, login):
    login("a@example.com", "password123")
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert r.status_code == 401


def test_protected_endpoints_require_valid_token(client):
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/cart", headers={"Authorization": "Bearer broken"}).status_code == 401
    r = client.post("/api/products", json={"name": "x", "price": 1, "stock": 1})
    assert r.status_code == 401


def test_products_are_public_and_creatable_by_logged_in_user(client, login, make_product):
    headers = login()
    p = make_product(headers, name="りんご", price=150, stock=5)

    r = client.get("/api/products")  # ログイン不要
    assert r.status_code == 200
    assert [x["name"] for x in r.json()] == ["りんご"]

    r = client.get(f"/api/products/{p['id']}")
    assert r.status_code == 200
    assert r.json()["price"] == 150 and r.json()["stock"] == 5

    assert client.get("/api/products/999").status_code == 404


def test_product_validation(client, login):
    headers = login()
    r = client.post("/api/products", json={"name": "x", "price": -1, "stock": 1}, headers=headers)
    assert r.status_code == 422
    r = client.post("/api/products", json={"name": "x", "price": 1, "stock": -1}, headers=headers)
    assert r.status_code == 422
