import os
import tempfile

# アプリ import 前に DB を SQLite に差し替える（PostgreSQL 実機が無い環境のためのフォールバック）
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["JWT_SECRET"] = "test-secret"  # main は未設定だと import 時に止まる

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import Base, engine

main.PBKDF2_ITERATIONS = 1_000  # テスト高速化のみ。検証ロジックは保存値の回数を使う


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return TestClient(main.app)


def make_user(client, email="a@example.com"):
    r = client.post("/api/auth/register", json={"email": email, "name": "Taro", "password": "password123"})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return make_user(client)


@pytest.fixture
def client_id(client, auth):
    r = client.post("/api/clients", json={"name": "株式会社サンプル", "address": "東京都千代田区1-1"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]
