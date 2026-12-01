import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import jwt
from conftest import make_user

from app.db import Initiative, SessionLocal
from app.main import app_today

# アプリと同じ時計（APP_TZ、既定 Asia/Tokyo）で当日を決める。import 時に固定する
TODAY = app_today()
PAST = (TODAY - timedelta(days=1)).isoformat()
FUTURE = (TODAY + timedelta(days=1)).isoformat()


def make(client, auth, **extra):
    body = {"title": "取り組み", "area": "career", **extra}
    r = client.post("/api/initiatives", json=body, headers=auth)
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


def test_register_duplicate_email(client):
    make_user(client)
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "X", "password": "password123"})
    assert r.status_code == 409


def test_login_wrong_password(client):
    make_user(client)
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrongpass1"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_expired_token_is_401(client, auth):
    token = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        "test-secret-at-least-32-bytes-long",
        algorithm="HS256",
    )
    assert client.get("/api/initiatives", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_requires_token(client):
    assert client.get("/api/initiatives").status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer garbage"}).status_code == 401


# --- 取り組み CRUD ---
def test_initiative_crud(client, auth):
    ini = make(client, auth, title="PL/PM", priority="high", next_action="打診", next_action_due="2026-12-05")
    assert ini["status"] == "active"
    assert ini["next_action_due"] == "2026-12-05"
    assert ini["review_on"] is None

    r = client.get(f"/api/initiatives/{ini['id']}", headers=auth)
    assert r.status_code == 200 and r.json()["title"] == "PL/PM"

    r = client.patch(f"/api/initiatives/{ini['id']}", json={"status": "done", "next_action_due": None}, headers=auth)
    assert r.status_code == 200
    assert r.json()["status"] == "done"
    assert r.json()["next_action_due"] is None
    assert r.json()["title"] == "PL/PM"  # 省略した項目は変わらない

    r = client.delete(f"/api/initiatives/{ini['id']}", headers=auth)
    assert r.status_code == 204
    assert client.get(f"/api/initiatives/{ini['id']}", headers=auth).status_code == 404


def test_initiative_validation(client, auth):
    assert client.post("/api/initiatives", json={"title": "x", "area": "hobby"}, headers=auth).status_code == 422
    assert client.post("/api/initiatives", json={"title": "", "area": "life"}, headers=auth).status_code == 422
    ini = make(client, auth)
    assert client.patch(f"/api/initiatives/{ini['id']}", json={"title": None}, headers=auth).status_code == 422
    assert client.patch(f"/api/initiatives/{ini['id']}", json={"status": "closed"}, headers=auth).status_code == 422


def test_list_filter_by_area_and_status(client, auth):
    make(client, auth, title="A", area="career", status="active")
    make(client, auth, title="B", area="career", status="waiting")
    make(client, auth, title="C", area="life", status="active")

    def titles(query):
        r = client.get(f"/api/initiatives{query}", headers=auth)
        assert r.status_code == 200
        return sorted(i["title"] for i in r.json())

    assert titles("") == ["A", "B", "C"]
    assert titles("?area=career") == ["A", "B"]
    assert titles("?status=active") == ["A", "C"]
    assert titles("?area=career&status=active") == ["A"]
    assert client.get("/api/initiatives?area=hobby", headers=auth).status_code == 422


# --- 進捗ログ ---
def test_progress_logs(client, auth):
    ini = make(client, auth)
    for body in ["1回目", "2回目"]:
        r = client.post(f"/api/initiatives/{ini['id']}/logs", json={"body": body}, headers=auth)
        assert r.status_code == 201
    r = client.get(f"/api/initiatives/{ini['id']}/logs", headers=auth)
    assert [log["body"] for log in r.json()] == ["1回目", "2回目"]  # 時系列順
    assert client.post(f"/api/initiatives/{ini['id']}/logs", json={"body": ""}, headers=auth).status_code == 422
    # 編集・削除の API は無い
    log_id = r.json()[0]["id"]
    assert client.delete(f"/api/initiatives/{ini['id']}/logs/{log_id}", headers=auth).status_code in (404, 405)
    # 取り組みを消すとログも消える（外部キー違反にならない）
    assert client.delete(f"/api/initiatives/{ini['id']}", headers=auth).status_code == 204


# --- ダッシュボード ---
def test_dashboard_counts(client, auth):
    make(client, auth, area="career", status="active")
    make(client, auth, area="career", status="done")
    make(client, auth, area="sidejob", status="active")
    make(client, auth, area="investment", status="waiting")
    other = make_user(client, "b@example.com")
    make(client, other, area="life", status="on_hold")  # 他人の分は数えない

    d = client.get("/api/dashboard", headers=auth).json()
    assert d["today"] == TODAY.isoformat()
    assert d["status_counts"] == {"active": 2, "waiting": 1, "on_hold": 0, "done": 1}
    assert d["area_counts"] == {"career": 2, "sidejob": 1, "learning": 0, "investment": 1, "life": 0, "other": 0}


def test_dashboard_alerts(client, auth):
    due_past = make(client, auth, title="期限切れ", next_action_due=PAST)
    make(client, auth, title="期限が今日", next_action_due=TODAY.isoformat())
    make(client, auth, title="期限が未来", next_action_due=FUTURE)
    make(client, auth, title="完了済みの期限切れ", status="done", next_action_due=PAST, review_on=PAST)
    review_past = make(client, auth, title="見直し日超過", status="on_hold", review_on=PAST)
    make(client, auth, title="見直し日が未来", review_on=FUTURE)
    make(client, auth, title="見直し日が今日", review_on=TODAY.isoformat())
    make(client, auth, title="日付なし")

    d = client.get("/api/dashboard", headers=auth).json()
    assert [i["title"] for i in d["overdue_actions"]] == ["期限切れ"]
    assert [i["title"] for i in d["overdue_reviews"]] == ["見直し日超過"]

    # done にするとアラートから消える
    client.patch(f"/api/initiatives/{due_past['id']}", json={"status": "done"}, headers=auth)
    client.patch(f"/api/initiatives/{review_past['id']}", json={"status": "done"}, headers=auth)
    d = client.get("/api/dashboard", headers=auth).json()
    assert d["overdue_actions"] == [] and d["overdue_reviews"] == []


def test_dashboard_recent(client, auth):
    old = make(client, auth, title="古い")
    make(client, auth, title="新しい")
    with SessionLocal() as db:  # 8日前に更新された状態を作る
        db.get(Initiative, old["id"]).updated_at = datetime.now() - timedelta(days=8)
        db.commit()
    d = client.get("/api/dashboard", headers=auth).json()
    assert [i["title"] for i in d["recent"]] == ["新しい"]

    # 進捗ログの追記も更新扱いで、先頭に来る
    client.post(f"/api/initiatives/{old['id']}/logs", json={"body": "再開"}, headers=auth)
    d = client.get("/api/dashboard", headers=auth).json()
    assert [i["title"] for i in d["recent"]] == ["古い", "新しい"]


# --- 他人のデータ ---
def test_other_users_data_is_hidden(client, auth):
    ini = make(client, auth, next_action_due=PAST)
    client.post(f"/api/initiatives/{ini['id']}/logs", json={"body": "メモ"}, headers=auth)
    other = make_user(client, "b@example.com")
    path = f"/api/initiatives/{ini['id']}"
    assert client.get("/api/initiatives", headers=other).json() == []
    assert client.get(path, headers=other).status_code == 404
    assert client.patch(path, json={"title": "x"}, headers=other).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.get(f"{path}/logs", headers=other).status_code == 404
    assert client.post(f"{path}/logs", json={"body": "x"}, headers=other).status_code == 404
    d = client.get("/api/dashboard", headers=other).json()
    assert d["overdue_actions"] == [] and d["overdue_reviews"] == [] and d["recent"] == []
    assert sum(d["status_counts"].values()) == 0


# --- seed ---
def test_seed_inserts_ten_once(client, auth):
    backend = Path(__file__).resolve().parent.parent

    def run():
        return subprocess.run([sys.executable, "seed.py", "a@example.com"], cwd=backend,
                              capture_output=True, text=True, check=True).stdout

    assert "seeded 10" in run()
    assert "skip" in run()  # 2回目は入れない
    items = client.get("/api/initiatives", headers=auth).json()
    assert len(items) == 10
    assert all(i["next_action_due"] is None and i["review_on"] is None for i in items)  # 嘘の日付を作らない
    review = next(i for i in items if i["title"].startswith("半年レビュー"))
    logs = client.get(f"/api/initiatives/{review['id']}/logs", headers=auth).json()
    assert "約半年後" in logs[0]["body"]
