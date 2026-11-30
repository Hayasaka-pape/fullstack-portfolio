from app.db import SessionLocal, User

PASSWORD = "password123"


def test_register_returns_user_without_password(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": PASSWORD})
    assert r.status_code == 201
    assert r.json() == {"id": 1, "email": "a@example.com", "name": "A"}


def test_password_is_stored_hashed(client):
    client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": PASSWORD})
    with SessionLocal() as db:
        stored = db.query(User).one().password_hash
    assert PASSWORD not in stored
    assert stored.startswith("pbkdf2_sha256$")


def test_register_duplicate_email_is_409(client):
    body = {"email": "a@example.com", "name": "A", "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_register_validation_is_422(client):
    assert client.post("/api/auth/register", json={"email": "bad", "name": "A", "password": PASSWORD}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "short"}).status_code == 422


def test_login_success_and_token_works(client):
    client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": PASSWORD})
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/resources", headers=headers).status_code == 200


def test_login_wrong_password_is_401(client):
    client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": PASSWORD})
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_login_unknown_email_is_401(client):
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert r.status_code == 401


def test_protected_endpoints_require_token(client):
    assert client.get("/api/resources").status_code == 401
    assert client.get("/api/reservations/mine").status_code == 401
    assert client.get("/api/resources", headers={"Authorization": "Bearer invalid"}).status_code == 401
