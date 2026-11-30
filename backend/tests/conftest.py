import os
import tempfile

# 同時実行テストのため、:memory: ではなくファイルの SQLite を使う（app の import より前に設定する）
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "password123"


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture
def client():
    return TestClient(app)


def signup(client: TestClient, email: str) -> dict:
    r = client.post("/api/auth/register", json={"email": email, "name": email.split("@")[0], "password": PASSWORD})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def alice(client):
    return signup(client, "alice@example.com")


@pytest.fixture
def bob(client):
    return signup(client, "bob@example.com")


@pytest.fixture
def resource_id(client, alice):
    r = client.post("/api/resources", json={"name": "会議室A", "description": "6名"}, headers=alice)
    assert r.status_code == 201, r.text
    return r.json()["id"]
