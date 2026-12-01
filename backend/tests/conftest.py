import os
import tempfile

# app を import する前に DB をテスト用 SQLite に差し替える
_tmpdir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/test.db"
os.environ["JWT_SECRET"] = "test-secret"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:  # lifespan でテーブルが作られる
        yield c


@pytest.fixture
def auth(client):
    """ユーザーを登録・ログインして Authorization ヘッダーを返す関数。"""

    def _auth(email: str = "fan@example.com") -> dict[str, str]:
        reg = client.post(
            "/api/auth/register",
            json={"email": email, "name": "サポーター", "password": "password123"},
        )
        assert reg.status_code == 201, reg.text
        res = client.post("/api/auth/login", json={"email": email, "password": "password123"})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return _auth
