import os

os.environ.setdefault(
    "DATABASE_URL",
    "mysql+pymysql://portfolio:portfolio@127.0.0.1:3306/subscriptions_test?charset=utf8mb4",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers(client):
    def login_as(email):
        client.post(
            "/api/auth/register", json={"email": email, "name": "User", "password": "password123"}
        )
        res = client.post("/api/auth/login", json={"email": email, "password": "password123"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return login_as


@pytest.fixture
def headers(auth_headers):
    return auth_headers("alice@example.com")
