import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db import Base, get_db
from main import app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    def override_get_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)  # with を使わない＝lifespan（本番DBの create_all）を走らせない
    app.dependency_overrides.clear()


@pytest.fixture
def auth(client):
    """ユーザーを登録・ログインし、Authorization ヘッダを返す関数。"""

    def make(email="alice@example.com", password="password123", name="Alice"):
        r = client.post("/api/auth/register", json={"email": email, "name": name, "password": password})
        assert r.status_code == 201, r.text
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return make
