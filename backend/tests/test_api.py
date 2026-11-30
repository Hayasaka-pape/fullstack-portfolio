import pytest

NEW = {"company": "Acme", "role": "Backend Engineer", "source": "Indeed", "applied_on": "2026-11-01"}


def create(client, headers, **overrides):
    r = client.post("/api/applications", json={**NEW, **overrides}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- 認証 ----------

def test_register_returns_user_without_password(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "password123"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "a@example.com" and body["name"] == "A"
    assert "password" not in body and "password_hash" not in body


def test_register_duplicate_email_409(client, auth):
    auth(email="dup@example.com")
    r = client.post("/api/auth/register", json={"email": "DUP@example.com", "name": "B", "password": "password123"})
    assert r.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "name": "A", "password": "password123"},
        {"email": "a@example.com", "name": "A", "password": "short"},
        {"email": "a@example.com", "name": "", "password": "password123"},
    ],
)
def test_register_validation_422(client, payload):
    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_login_wrong_password_401(client, auth):
    auth(email="a@example.com", password="password123")
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrongpass1"})
    assert r.status_code == 401
    assert "detail" in r.json()


def test_login_unknown_user_401(client):
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert r.status_code == 401


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid.token.here"}])
def test_applications_require_auth(client, headers):
    assert client.get("/api/applications", headers=headers).status_code == 401
    assert client.post("/api/applications", json=NEW, headers=headers).status_code == 401


# ---------- 応募 CRUD ----------

def test_create_and_get(client, auth):
    h = auth()
    created = create(client, h, memo="一次面接の準備", interview_at="2026-12-05T14:00:00")
    assert created["status"] == "applied"
    assert created["outcome"] is None
    assert created["memo"] == "一次面接の準備"
    assert created["interview_at"] == "2026-12-05T14:00:00"

    r = client.get(f"/api/applications/{created['id']}", headers=h)
    assert r.status_code == 200
    assert r.json() == created


def test_create_missing_required_422(client, auth):
    h = auth()
    body = {k: v for k, v in NEW.items() if k != "company"}
    assert client.post("/api/applications", json=body, headers=h).status_code == 422


def test_create_whitespace_only_422(client, auth):
    h = auth()
    assert client.post("/api/applications", json={**NEW, "company": "   "}, headers=h).status_code == 422


def test_update_fields(client, auth):
    h = auth()
    item = create(client, h)
    r = client.patch(f"/api/applications/{item['id']}", json={"role": "SRE", "memo": "更新"}, headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "SRE" and body["memo"] == "更新"
    assert body["company"] == "Acme"  # 送っていない項目は変わらない
    assert body["updated_at"] >= item["updated_at"]


def test_update_null_on_required_field_422(client, auth):
    h = auth()
    item = create(client, h)
    r = client.patch(f"/api/applications/{item['id']}", json={"company": None}, headers=h)
    assert r.status_code == 422


def test_delete(client, auth):
    h = auth()
    item = create(client, h)
    assert client.delete(f"/api/applications/{item['id']}", headers=h).status_code == 204
    assert client.get(f"/api/applications/{item['id']}", headers=h).status_code == 404


def test_missing_id_404(client, auth):
    h = auth()
    assert client.get("/api/applications/9999", headers=h).status_code == 404
    assert client.patch("/api/applications/9999", json={"memo": "x"}, headers=h).status_code == 404
    assert client.delete("/api/applications/9999", headers=h).status_code == 404


# ---------- ステータス・outcome ----------

def test_status_transition_forward_and_backward(client, auth):
    h = auth()
    item = create(client, h)
    url = f"/api/applications/{item['id']}"
    for status in ["screening", "interview", "result", "interview", "applied"]:
        r = client.patch(url, json={"status": status}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == status


def test_result_with_outcome_and_back_clears_outcome(client, auth):
    h = auth()
    item = create(client, h)
    url = f"/api/applications/{item['id']}"
    r = client.patch(url, json={"status": "result", "outcome": "offer"}, headers=h)
    assert r.status_code == 200
    assert r.json()["outcome"] == "offer"

    r = client.patch(url, json={"status": "interview"}, headers=h)  # 差し戻し
    assert r.status_code == 200
    assert r.json()["outcome"] is None


def test_outcome_without_result_422(client, auth):
    h = auth()
    r = client.post("/api/applications", json={**NEW, "outcome": "offer"}, headers=h)
    assert r.status_code == 422
    item = create(client, h)
    r = client.patch(f"/api/applications/{item['id']}", json={"outcome": "rejected"}, headers=h)
    assert r.status_code == 422


def test_invalid_status_422(client, auth):
    h = auth()
    r = client.post("/api/applications", json={**NEW, "status": "hired"}, headers=h)
    assert r.status_code == 422
    assert "detail" in r.json()

    item = create(client, h)
    r = client.patch(f"/api/applications/{item['id']}", json={"status": "hired"}, headers=h)
    assert r.status_code == 422

    r = client.patch(f"/api/applications/{item['id']}", json={"status": "result", "outcome": "maybe"}, headers=h)
    assert r.status_code == 422

    assert client.get("/api/applications?status=hired", headers=h).status_code == 422


# ---------- 一覧・絞り込み ----------

def test_list_filter_by_status(client, auth):
    h = auth()
    a = create(client, h, company="A")
    b = create(client, h, company="B", status="interview")
    c = create(client, h, company="C", status="interview")

    r = client.get("/api/applications?status=interview", headers=h)
    assert r.status_code == 200
    assert {x["id"] for x in r.json()} == {b["id"], c["id"]}

    r = client.get("/api/applications?status=applied", headers=h)
    assert [x["id"] for x in r.json()] == [a["id"]]

    assert client.get("/api/applications?status=result", headers=h).json() == []
    assert len(client.get("/api/applications", headers=h).json()) == 3


def test_filter_after_status_change(client, auth):
    h = auth()
    item = create(client, h)
    r = client.patch(f"/api/applications/{item['id']}", json={"status": "interview"}, headers=h)
    assert r.status_code == 200

    r = client.get("/api/applications?status=interview", headers=h)
    assert r.status_code == 200
    assert [x["id"] for x in r.json()] == [item["id"]]


def test_list_ordered_by_updated_at_desc(client, auth):
    h = auth()
    first = create(client, h, company="First")
    second = create(client, h, company="Second")
    assert [x["id"] for x in client.get("/api/applications", headers=h).json()] == [second["id"], first["id"]]

    client.patch(f"/api/applications/{first['id']}", json={"memo": "touched"}, headers=h)
    assert [x["id"] for x in client.get("/api/applications", headers=h).json()] == [first["id"], second["id"]]


# ---------- 他人のデータ ----------

def test_other_users_data_is_hidden(client, auth):
    alice = auth(email="alice@example.com")
    bob = auth(email="bob@example.com")
    item = create(client, alice)
    url = f"/api/applications/{item['id']}"

    assert client.get("/api/applications", headers=bob).json() == []
    assert client.get(url, headers=bob).status_code == 404
    assert client.patch(url, json={"status": "result"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404

    # Bob の操作で Alice のデータは変わっていない
    r = client.get(url, headers=alice)
    assert r.status_code == 200
    assert r.json()["status"] == "applied"
