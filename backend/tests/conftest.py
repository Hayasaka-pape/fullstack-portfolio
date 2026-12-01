import os

import psycopg
import pytest

# 実 PostgreSQL 上にテスト専用DBを作り、終了時に破棄する
PG_ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql://portfolio:portfolio@127.0.0.1:5432/postgres")
TEST_DB = "football_stats_test"

with psycopg.connect(PG_ADMIN_URL, autocommit=True) as conn:
    conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
    conn.execute(f"CREATE DATABASE {TEST_DB}")

os.environ["DATABASE_URL"] = f"postgresql+psycopg://portfolio:portfolio@127.0.0.1:5432/{TEST_DB}"
os.environ["JWT_SECRET"] = "test-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def _app():
    with TestClient(app) as c:  # lifespan でテーブル作成
        yield c
    engine.dispose()
    with psycopg.connect(PG_ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")


@pytest.fixture
def client(_app):
    with engine.begin() as conn:
        conn.exec_driver_sql("TRUNCATE users, leagues, teams, matches RESTART IDENTITY CASCADE")
    return _app


@pytest.fixture
def login(client):
    """ユーザーを登録してログインし、Authorization ヘッダーを返す"""
    def _login(email: str) -> dict:
        client.post("/api/auth/register", json={"email": email, "name": "user", "password": "password123"})
        res = client.post("/api/auth/login", json={"email": email, "password": "password123"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}
    return _login
