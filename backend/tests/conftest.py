import os
import tempfile

import pytest

# app.db はインポート時にエンジンを作るので、その前にテスト用の一時SQLiteへ向ける
_tmpdir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir.name}/test.db"

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.db import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def fast_hash(monkeypatch):
    # 本番の反復回数はテストには重すぎる。検証側は保存値の回数を使うので整合は保たれる
    monkeypatch.setattr(main, "PBKDF2_ITERATIONS", 1_000)


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(main.app) as c:  # lifespan で create_all
        yield c


def signup(client: TestClient, email: str) -> dict[str, str]:
    client.post("/api/auth/register", json={"email": email, "name": "テスト", "password": "password123"})
    res = client.post("/api/auth/login", json={"email": email, "password": "password123"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return signup(client, "alice@example.com")


@pytest.fixture
def other_auth(client):
    return signup(client, "bob@example.com")


@pytest.fixture
def habit_id(client, auth):
    return client.post("/api/habits", json={"name": "読書"}, headers=auth).json()["id"]
