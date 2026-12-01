def register(client, email="bob@example.com", password="password123"):
    return client.post(
        "/api/auth/register", json={"email": email, "name": "Bob", "password": password}
    )


def test_register_and_login(client):
    res = register(client)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "bob@example.com"
    assert "password_hash" not in body

    res = client.post(
        "/api/auth/login", json={"email": "bob@example.com", "password": "password123"}
    )
    assert res.status_code == 200
    assert res.json()["token_type"] == "bearer"
    assert res.json()["access_token"]


def test_register_duplicate_email(client):
    register(client)
    res = register(client)
    assert res.status_code == 409


def test_register_invalid_input(client):
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, password="short").status_code == 422


def test_login_wrong_password(client):
    register(client)
    res = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "wrong-pass"})
    assert res.status_code == 401
    assert "detail" in res.json()


def test_login_unknown_email(client):
    res = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert res.status_code == 401
    assert "detail" in res.json()


def test_requires_token(client):
    assert client.get("/api/subscriptions").status_code == 401
    res = client.get("/api/subscriptions", headers={"Authorization": "Bearer broken"})
    assert res.status_code == 401
    # 一覧以外もトークン無しでは 401（存在しない id でも認証が先に走る）
    assert client.post("/api/subscriptions", json={}).status_code == 401
    assert client.get("/api/subscriptions/1").status_code == 401
    assert client.patch("/api/subscriptions/1", json={"amount": 1}).status_code == 401
    assert client.delete("/api/subscriptions/1").status_code == 401
