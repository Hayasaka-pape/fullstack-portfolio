"""mongomock で MongoDB を差し替えて API を検証する。実 MongoDB サーバーは使わない。"""
import mongomock
import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "PBKDF2_ITERATIONS", 1000)  # テスト高速化のため
    db = mongomock.MongoClient()["readlist_test"]
    main.ensure_indexes(db)
    main.app.dependency_overrides[main.get_db] = lambda: db
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def signup(client, email="alice@example.com", password="password123"):
    r = client.post("/api/auth/register", json={"email": email, "name": "名前", "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def add(client, headers, url, title="タイトル", note="", tags=()):
    r = client.post("/api/items", headers=headers, json={"url": url, "title": title, "note": note, "tags": list(tags)})
    assert r.status_code == 201, r.text
    return r.json()


# ---- 認証 ----
def test_register_and_login(client):
    r = client.post("/api/auth/register", json={"email": "Bob@Example.com", "name": "Bob", "password": "password123"})
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "bob@example.com" and body["name"] == "Bob" and "password_hash" not in body
    r = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer" and r.json()["access_token"]


def test_register_duplicate_email_409(client):
    signup(client)
    r = client.post("/api/auth/register", json={"email": "ALICE@example.com", "name": "x", "password": "password123"})
    assert r.status_code == 409
    assert "detail" in r.json()


def test_register_validation_422(client):
    r = client.post("/api/auth/register", json={"email": "not-an-email", "name": "x", "password": "password123"})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "x", "password": "short"})
    assert r.status_code == 422


def test_login_wrong_password_401(client):
    signup(client)
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert r.status_code == 401


def test_items_require_auth_401(client):
    assert client.get("/api/items").status_code == 401
    assert client.post("/api/items", json={"url": "https://a.example", "title": "t"}).status_code == 401
    assert client.get("/api/items", headers={"Authorization": "Bearer broken"}).status_code == 401


# ---- CRUD ----
def test_item_crud(client):
    h = signup(client)
    item = add(client, h, "https://example.com/a", title="記事A", note="メモ", tags=["python", " db ", "python", ""])
    assert item["tags"] == ["python", "db"]  # 前後空白除去・空要素除去・重複除去
    assert item["is_read"] is False and item["created_at"]
    assert len(item["id"]) == 24  # ObjectId の文字列表現

    r = client.get(f"/api/items/{item['id']}", headers=h)
    assert r.status_code == 200 and r.json() == item

    r = client.patch(f"/api/items/{item['id']}", headers=h, json={"title": "記事A改", "tags": ["go"]})
    assert r.status_code == 200
    assert r.json()["title"] == "記事A改" and r.json()["tags"] == ["go"] and r.json()["note"] == "メモ"

    r = client.patch(f"/api/items/{item['id']}", headers=h, json={"is_read": True})
    assert r.status_code == 200 and r.json()["is_read"] is True
    r = client.patch(f"/api/items/{item['id']}", headers=h, json={"is_read": False})
    assert r.json()["is_read"] is False

    r = client.delete(f"/api/items/{item['id']}", headers=h)
    assert r.status_code == 204
    assert client.get(f"/api/items/{item['id']}", headers=h).status_code == 404
    assert client.delete(f"/api/items/{item['id']}", headers=h).status_code == 404


def test_item_title_required_422(client):
    h = signup(client)
    r = client.post("/api/items", headers=h, json={"url": "https://example.com", "title": ""})
    assert r.status_code == 422


def test_invalid_id_404(client):
    h = signup(client)
    assert client.get("/api/items/not-an-objectid", headers=h).status_code == 404
    assert client.get("/api/items/0123456789abcdef01234567", headers=h).status_code == 404


# ---- URL 不正 422 / 重複 409 ----
@pytest.mark.parametrize("url", ["not-a-url", "example.com", "ftp://example.com/file", "https://", "https://exa mple.com", ""])
def test_invalid_url_422(client, url):
    h = signup(client)
    r = client.post("/api/items", headers=h, json={"url": url, "title": "t"})
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)


def test_patch_invalid_url_422(client):
    h = signup(client)
    item = add(client, h, "https://example.com/a")
    r = client.patch(f"/api/items/{item['id']}", headers=h, json={"url": "javascript:alert(1)"})
    assert r.status_code == 422


def test_duplicate_url_409(client):
    h = signup(client)
    add(client, h, "https://example.com/a")
    r = client.post("/api/items", headers=h, json={"url": "https://example.com/a", "title": "again"})
    assert r.status_code == 409
    assert "detail" in r.json()


def test_patch_to_duplicate_url_409(client):
    h = signup(client)
    add(client, h, "https://example.com/a")
    b = add(client, h, "https://example.com/b")
    r = client.patch(f"/api/items/{b['id']}", headers=h, json={"url": "https://example.com/a"})
    assert r.status_code == 409


def test_same_url_allowed_for_different_users(client):
    h1 = signup(client, "alice@example.com")
    h2 = signup(client, "bob@example.com")
    add(client, h1, "https://example.com/a")
    add(client, h2, "https://example.com/a")  # 201 になること（unique は user_id×url）


# ---- 絞り込み・並び順 ----
def test_filters_and_sort(client):
    h = signup(client)
    a = add(client, h, "https://example.com/1", title="Python入門", tags=["python", "tutorial"])
    b = add(client, h, "https://example.com/2", title="MongoDB設計", note="ドキュメント指向とPYTHON", tags=["db"])
    c = add(client, h, "https://example.com/3", title="Go の並行処理", tags=["go", "tutorial"])
    client.patch(f"/api/items/{a['id']}", headers=h, json={"is_read": True})

    def ids(**params):
        r = client.get("/api/items", headers=h, params=params)
        assert r.status_code == 200
        return [i["id"] for i in r.json()]

    assert ids() == [c["id"], b["id"], a["id"]]  # 保存日時の降順
    assert ids(tag="tutorial") == [c["id"], a["id"]]
    assert ids(tag="tut") == []  # タグは完全一致
    assert ids(q="python") == [b["id"], a["id"]]  # タイトル・メモの部分一致、大文字小文字無視
    assert ids(q="mongo") == [b["id"]]
    assert ids(q=".*") == []  # 正規表現として解釈しない
    assert ids(unread="true") == [c["id"], b["id"]]
    assert ids(unread="false") == [c["id"], b["id"], a["id"]]
    assert ids(tag="tutorial", unread="true") == [c["id"]]
    assert ids(tag="tutorial", q="go", unread="true") == [c["id"]]


# ---- 他人のデータが見えない ----
def test_other_users_items_are_hidden(client):
    h1 = signup(client, "alice@example.com")
    h2 = signup(client, "bob@example.com")
    item = add(client, h1, "https://example.com/secret", tags=["private"])

    assert client.get("/api/items", headers=h2).json() == []
    assert client.get("/api/items", headers=h2, params={"tag": "private"}).json() == []
    assert client.get(f"/api/items/{item['id']}", headers=h2).status_code == 404
    assert client.patch(f"/api/items/{item['id']}", headers=h2, json={"is_read": True}).status_code == 404
    assert client.delete(f"/api/items/{item['id']}", headers=h2).status_code == 404

    # 本人側は何も変わっていない
    r = client.get(f"/api/items/{item['id']}", headers=h1)
    assert r.status_code == 200 and r.json()["is_read"] is False


# ---- スモーク代替：一連の利用フロー ----
def test_smoke_flow(client):
    """実サーバー起動の代わりに、TestClient で画面操作と同じ順序の API 呼び出しを通す。"""
    h = signup(client, "flow@example.com")
    first = add(client, h, "https://example.com/first", title="最初の記事", tags=["news"])
    second = add(client, h, "https://example.com/second", title="次の記事", note="あとで", tags=["news", "tech"])

    listed = client.get("/api/items", headers=h).json()
    assert [i["title"] for i in listed] == ["次の記事", "最初の記事"]

    client.patch(f"/api/items/{first['id']}", headers=h, json={"is_read": True})
    unread = client.get("/api/items", headers=h, params={"unread": "true"}).json()
    assert [i["id"] for i in unread] == [second["id"]]

    edited = client.patch(f"/api/items/{second['id']}", headers=h, json={"title": "次の記事（編集済）", "tags": ["tech"]}).json()
    assert edited["title"] == "次の記事（編集済）"
    assert [i["id"] for i in client.get("/api/items", headers=h, params={"tag": "news"}).json()] == [first["id"]]

    assert client.delete(f"/api/items/{first['id']}", headers=h).status_code == 204
    assert [i["id"] for i in client.get("/api/items", headers=h).json()] == [second["id"]]
