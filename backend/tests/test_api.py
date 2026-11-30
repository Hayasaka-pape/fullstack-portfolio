from contextlib import contextmanager

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from db import Tag, User


def signup(client, email="alice@example.com", name="Alice", password="password123"):
    r = client.post("/api/auth/register", json={"email": email, "name": name, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def create_post(client, headers, **fields):
    data = {"title": "タイトル", "body": "本文", "status": "draft", "tags": []} | fields
    r = client.post("/api/posts", json=data, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@contextmanager
def count_queries(engine):
    statements = []

    def on_execute(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", on_execute)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", on_execute)


# ---- 認証 ----


def test_register_and_login(client):
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "password123"})
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "A"
    assert "password_hash" not in body and "password" not in body

    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["access_token"]


def test_password_is_hashed(client, engine):
    signup(client)
    with Session(engine) as db:
        stored = db.scalar(select(User.password_hash))
    assert stored != "password123"
    assert stored.startswith("scrypt$")


def test_register_duplicate_email(client):
    signup(client)
    r = client.post("/api/auth/register", json={"email": "alice@example.com", "name": "X", "password": "password123"})
    assert r.status_code == 409
    assert "detail" in r.json()


def test_register_validation(client):
    r = client.post("/api/auth/register", json={"email": "not-an-email", "name": "A", "password": "password123"})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "short"})
    assert r.status_code == 422


def test_login_failure(client):
    signup(client)
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert r.status_code == 401


def test_write_requires_auth(client):
    assert client.post("/api/posts", json={"title": "t", "body": "b"}).status_code == 401
    assert client.get("/api/posts/mine").status_code == 401
    bad = {"Authorization": "Bearer invalid.token.value"}
    assert client.post("/api/posts", json={"title": "t", "body": "b"}, headers=bad).status_code == 401


# ---- 記事 CRUD ----


def test_post_crud(client):
    h = signup(client)
    post = create_post(client, h, title="最初の記事", body="こんにちは", tags=["python", "fastapi"])
    assert post["status"] == "draft"
    assert post["author"]["name"] == "Alice"
    assert post["tags"] == ["fastapi", "python"]

    r = client.get(f"/api/posts/{post['id']}", headers=h)
    assert r.status_code == 200
    assert r.json()["title"] == "最初の記事"

    r = client.patch(f"/api/posts/{post['id']}", json={"title": "改題", "tags": ["sqlalchemy"]}, headers=h)
    assert r.status_code == 200
    assert r.json()["title"] == "改題"
    assert r.json()["body"] == "こんにちは"  # 指定しない項目は変わらない
    assert r.json()["tags"] == ["sqlalchemy"]

    assert client.delete(f"/api/posts/{post['id']}", headers=h).status_code == 204
    assert client.get(f"/api/posts/{post['id']}", headers=h).status_code == 404


def test_post_validation(client):
    h = signup(client)
    assert client.post("/api/posts", json={"title": "", "body": "b"}, headers=h).status_code == 422
    assert client.post("/api/posts", json={"title": "t", "body": "b", "status": "archived"}, headers=h).status_code == 422
    post = create_post(client, h)
    assert client.patch(f"/api/posts/{post['id']}", json={"status": "archived"}, headers=h).status_code == 422


def test_tags_auto_created_and_reused(client, engine):
    h = signup(client)
    p1 = create_post(client, h, tags=[" python ", "python", "web"])
    assert p1["tags"] == ["python", "web"]  # 前後空白の除去と重複除去
    create_post(client, h, tags=["python", "new"])
    with Session(engine) as db:
        names = db.scalars(select(Tag.name).order_by(Tag.name)).all()
    assert names == ["new", "python", "web"]  # 既存タグは再利用される


def test_nonexistent_post(client):
    h = signup(client)
    assert client.get("/api/posts/9999").status_code == 404
    assert client.patch("/api/posts/9999", json={"title": "x"}, headers=h).status_code == 404
    assert client.delete("/api/posts/9999", headers=h).status_code == 404


# ---- 他人の記事 ----


def test_other_user_cannot_edit_or_delete_published(client):
    alice = signup(client)
    bob = signup(client, email="bob@example.com", name="Bob")
    post = create_post(client, alice, title="Alice の記事", status="published")

    assert client.patch(f"/api/posts/{post['id']}", json={"title": "乗っ取り"}, headers=bob).status_code == 403
    assert client.delete(f"/api/posts/{post['id']}", headers=bob).status_code == 403

    r = client.get(f"/api/posts/{post['id']}")
    assert r.status_code == 200
    assert r.json()["title"] == "Alice の記事"


def test_other_user_cannot_touch_draft_and_gets_404(client):
    alice = signup(client)
    bob = signup(client, email="bob@example.com", name="Bob")
    post = create_post(client, alice, status="draft")

    # 下書きは存在自体を隠す：403 ではなく 404
    assert client.patch(f"/api/posts/{post['id']}", json={"title": "x"}, headers=bob).status_code == 404
    assert client.delete(f"/api/posts/{post['id']}", headers=bob).status_code == 404
    assert client.get(f"/api/posts/{post['id']}", headers=alice).status_code == 200


# ---- 下書きの隠蔽 ----


def test_draft_hidden_from_others(client):
    alice = signup(client)
    bob = signup(client, email="bob@example.com", name="Bob")
    draft = create_post(client, alice, title="下書き", status="draft")
    published = create_post(client, alice, title="公開", status="published")

    assert client.get(f"/api/posts/{draft['id']}").status_code == 404
    assert client.get(f"/api/posts/{draft['id']}", headers=bob).status_code == 404
    assert client.get(f"/api/posts/{draft['id']}", headers=alice).status_code == 200

    ids = [p["id"] for p in client.get("/api/posts").json()]
    assert ids == [published["id"]]

    author_posts = client.get(f"/api/authors/{draft['author']['id']}").json()["posts"]
    assert [p["id"] for p in author_posts] == [published["id"]]

    mine = client.get("/api/posts/mine", headers=alice).json()
    assert {p["id"] for p in mine} == {draft["id"], published["id"]}
    assert client.get("/api/posts/mine", headers=bob).json() == []


# ---- 状態遷移と published_at ----


def test_publish_sets_published_at_and_unpublish_clears_it(client):
    h = signup(client)
    post = create_post(client, h, status="draft")
    assert post["published_at"] is None

    r = client.patch(f"/api/posts/{post['id']}", json={"status": "published"}, headers=h)
    first = r.json()["published_at"]
    assert r.json()["status"] == "published"
    assert first is not None

    # 公開中の編集では published_at は変わらない
    r = client.patch(f"/api/posts/{post['id']}", json={"title": "編集", "status": "published"}, headers=h)
    assert r.json()["published_at"] == first

    r = client.patch(f"/api/posts/{post['id']}", json={"status": "draft"}, headers=h)
    assert r.json()["status"] == "draft"
    assert r.json()["published_at"] is None
    assert client.get(f"/api/posts/{post['id']}").status_code == 404

    # 再公開で再記録
    r = client.patch(f"/api/posts/{post['id']}", json={"status": "published"}, headers=h)
    assert r.json()["published_at"] is not None
    assert r.json()["published_at"] != first


def test_create_as_published(client):
    h = signup(client)
    post = create_post(client, h, status="published")
    assert post["published_at"] is not None
    assert client.get(f"/api/posts/{post['id']}").status_code == 200


# ---- 検索・タグ絞り込み・ページング ----


def test_search_by_q(client):
    h = signup(client)
    a = create_post(client, h, title="FastAPI 入門", body="基本", status="published")
    b = create_post(client, h, title="雑記", body="SQLAlchemy と FastAPI の話", status="published")
    create_post(client, h, title="料理", body="カレー", status="published")
    create_post(client, h, title="FastAPI 下書き", body="", status="draft")

    ids = {p["id"] for p in client.get("/api/posts", params={"q": "FastAPI"}).json()}
    assert ids == {a["id"], b["id"]}  # タイトル・本文の両方にヒット、下書きは除外
    assert client.get("/api/posts", params={"q": "存在しない語"}).json() == []
    # LIKE のワイルドカードはエスケープされる
    assert client.get("/api/posts", params={"q": "%"}).json() == []


def test_filter_by_tag(client):
    h = signup(client)
    a = create_post(client, h, title="A", tags=["python"], status="published")
    b = create_post(client, h, title="B", tags=["python", "web"], status="published")
    create_post(client, h, title="C", tags=["web"], status="published")
    create_post(client, h, title="D", tags=["python"], status="draft")

    ids = {p["id"] for p in client.get("/api/posts", params={"tag": "python"}).json()}
    assert ids == {a["id"], b["id"]}
    r = client.get("/api/posts", params={"tag": "python", "q": "B"}).json()
    assert [p["id"] for p in r] == [b["id"]]
    assert client.get("/api/posts", params={"tag": "none"}).json() == []


def test_paging(client):
    h = signup(client)
    ids = [create_post(client, h, title=f"記事{i}", status="published")["id"] for i in range(5)]
    newest_first = list(reversed(ids))

    page1 = client.get("/api/posts", params={"limit": 2, "offset": 0}).json()
    page3 = client.get("/api/posts", params={"limit": 2, "offset": 4}).json()
    assert [p["id"] for p in page1] == newest_first[:2]
    assert [p["id"] for p in page3] == newest_first[4:]

    assert client.get("/api/posts", params={"limit": 0}).status_code == 422
    assert client.get("/api/posts", params={"limit": 101}).status_code == 422
    assert client.get("/api/posts", params={"offset": -1}).status_code == 422


# ---- 著者ページ ----


def test_author_page(client):
    h = signup(client)
    post = create_post(client, h, title="公開記事", status="published")
    author_id = post["author"]["id"]

    r = client.get(f"/api/authors/{author_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Alice"
    assert "email" not in body
    assert [p["title"] for p in body["posts"]] == ["公開記事"]

    assert client.get("/api/authors/9999").status_code == 404


# ---- N+1 回避（クエリ数が記事件数に比例しない） ----


def _seed(client, headers_list, start, count):
    for i in range(start, start + count):
        h = headers_list[i % len(headers_list)]
        create_post(client, h, title=f"記事{i}", tags=[f"tag{i}", "common"], status="published")


def test_list_query_count_does_not_grow_with_posts(client, engine):
    authors = [signup(client, email=f"u{i}@example.com", name=f"U{i}") for i in range(3)]

    _seed(client, authors, 0, 2)
    with count_queries(engine) as few:
        assert len(client.get("/api/posts").json()) == 2

    _seed(client, authors, 2, 10)
    with count_queries(engine) as many:
        posts = client.get("/api/posts").json()
    assert len(posts) == 12
    assert all(p["author"]["name"] and len(p["tags"]) == 2 for p in posts)

    assert len(many) == len(few)
    assert 1 <= len(many) <= 2  # 記事＋著者（JOIN）1本、タグ（IN）1本


def test_author_page_query_count_does_not_grow_with_posts(client, engine):
    h = signup(client)
    author_id = create_post(client, h, title="first", tags=["a"], status="published")["author"]["id"]
    with count_queries(engine) as few:
        client.get(f"/api/authors/{author_id}")

    _seed(client, [h], 0, 10)
    with count_queries(engine) as many:
        assert len(client.get(f"/api/authors/{author_id}").json()["posts"]) == 11
    assert len(many) == len(few) >= 1
