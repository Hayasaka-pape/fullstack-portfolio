import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app


@pytest.fixture
def db_session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


@pytest.fixture
def client(db_session_factory):
    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def login(client):
    """ユーザーを登録してログインし、Authorization ヘッダーを返す。"""

    def _login(email: str = "alice@example.com", password: str = "password123") -> dict:
        r = client.post(
            "/api/auth/register", json={"email": email, "name": "テスト", "password": password}
        )
        assert r.status_code == 201, r.text
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login


@pytest.fixture
def make_product(client):
    def _make(headers: dict, name: str = "商品", price: int = 1000, stock: int = 10) -> dict:
        r = client.post(
            "/api/products",
            json={"name": name, "description": "説明", "price": price, "stock": stock},
            headers=headers,
        )
        assert r.status_code == 201, r.text
        return r.json()

    return _make
