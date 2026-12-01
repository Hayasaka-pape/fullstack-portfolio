import os
import tempfile

# DATABASE_URL が設定されていればその DB（例：実 PostgreSQL）で実行し、未設定なら一時 SQLite にする。
# 注意：各テストの前に全テーブルを drop/create するので、消えて困る DB を指定しないこと。
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
os.environ["JWT_SECRET"] = "test-secret-at-least-32-bytes-long"  # main は未設定だと import 時に止まる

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
