from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select

from auth import ALGORITHM, SECRET_KEY
from models import SessionLocal, User


def test_register_returns_user_and_hashes_password(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "password123"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "a@example.com" and body["name"] == "A"
    assert "password" not in body and "password_hash" not in body
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "a@example.com"))
        assert user.password_hash != "password123"
        assert user.password_hash.startswith("$2")


def test_register_duplicate_email_conflict(client, alice):
    r = client.post("/api/auth/register", json={"email": "alice@example.com", "name": "X", "password": "password123"})
    assert r.status_code == 409
    assert "detail" in r.json()


def test_register_validation_error(client):
    r = client.post("/api/auth/register", json={"email": "not-an-email", "name": "", "password": "short"})
    assert r.status_code == 422


def test_login_success_returns_jwt(client, alice):
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["access_token"].count(".") == 2


def test_login_wrong_password(client, alice):
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrongpass1"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_login_unknown_user(client):
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert r.status_code == 401


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/projects").status_code == 401


def test_protected_endpoint_rejects_bad_token(client):
    r = client.get("/api/projects", headers={"Authorization": "Bearer garbage.token.value"})
    assert r.status_code == 401


def test_expired_token_rejected(client):
    user_id = client.post("/api/auth/register", json={"email": "e@example.com", "name": "E", "password": "password123"}).json()["id"]
    expired = jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, SECRET_KEY, algorithm=ALGORITHM
    )
    r = client.get("/api/projects", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


def test_password_over_72_bytes(client, alice):
    # regression: 30 x "あ" is 30 chars but 90 bytes; bcrypt only uses the first 72 bytes
    r = client.post("/api/auth/register", json={"email": "j@example.com", "name": "J", "password": "あ" * 30})
    assert r.status_code == 422
    assert client.post("/api/auth/register", json={"email": "k@example.com", "name": "K", "password": "あ" * 24}).status_code == 201
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "x" * 73})
    assert r.status_code == 401


def test_email_is_case_insensitive(client, alice):
    r = client.post("/api/auth/register", json={"email": "Alice@Example.com", "name": "X", "password": "password123"})
    assert r.status_code == 409
    r = client.post("/api/auth/login", json={"email": "ALICE@example.com", "password": "password123"})
    assert r.status_code == 200


def test_blank_name_rejected(client):
    r = client.post("/api/auth/register", json={"email": "b@example.com", "name": "   ", "password": "password123"})
    assert r.status_code == 422
