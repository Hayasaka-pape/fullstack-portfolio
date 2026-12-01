import datetime as dt

import jwt

from app.main import SECRET_KEY


def register(client, email="alice@example.com", password="password123"):
    return client.post("/api/auth/register", json={"email": email, "name": "アリス", "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_user_without_password(client):
    res = register(client)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "alice@example.com"
    assert body["name"] == "アリス"
    assert "password" not in body and "password_hash" not in body


def test_register_duplicate_email_is_409(client):
    register(client)
    res = register(client)
    assert res.status_code == 409
    assert "detail" in res.json()


def test_register_validation(client):
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, password="short").status_code == 422


def test_login_success_and_token_works(client):
    register(client)
    res = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert client.get("/api/habits", headers=bearer(body["access_token"])).status_code == 200


def test_login_wrong_password_is_401(client):
    register(client)
    res = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrongpass"})
    assert res.status_code == 401


def test_login_unknown_email_is_401(client):
    res = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert res.status_code == 401


def test_missing_token_is_401(client):
    assert client.get("/api/habits").status_code == 401


def test_invalid_token_is_401(client):
    res = client.get("/api/habits", headers=bearer("not.a.jwt"))
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid token"


def test_token_signed_with_other_key_is_401(client):
    register(client)
    forged = jwt.encode({"sub": "1"}, "attacker-key", algorithm="HS256")
    assert client.get("/api/habits", headers=bearer(forged)).status_code == 401


def test_expired_token_is_401(client):
    register(client)
    exp = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    expired = jwt.encode({"sub": "1", "exp": exp}, SECRET_KEY, algorithm="HS256")
    assert client.get("/api/habits", headers=bearer(expired)).status_code == 401
