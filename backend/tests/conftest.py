import os
import sys
import tempfile
from pathlib import Path

# Point the app at a throwaway SQLite file BEFORE importing it, so the real DB is never touched.
_tmpdir = tempfile.mkdtemp(prefix="taskboard-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/test.db"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402
from models import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(client):
    def _make(email: str, name: str = "User", password: str = "password123") -> dict:
        r = client.post("/api/auth/register", json={"email": email, "name": name, "password": password})
        assert r.status_code == 201, r.text
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _make


@pytest.fixture
def alice(make_user):
    return make_user("alice@example.com", "Alice")


@pytest.fixture
def bob(make_user):
    return make_user("bob@example.com", "Bob")


@pytest.fixture
def project(client, alice):
    r = client.post("/api/projects", json={"name": "P1", "description": "d"}, headers=alice)
    assert r.status_code == 201
    return r.json()
