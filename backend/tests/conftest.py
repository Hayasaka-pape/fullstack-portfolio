import os
import tempfile

TEST_REDIS_URL = "redis://localhost:6379/15"

# app の import 時に DB エンジンと REDIS_URL が確定するため、import より前に設定する
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["REDIS_URL"] = TEST_REDIS_URL

import pytest  # noqa: E402
import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def redis_db():
    client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    client.flushdb()  # DB 15 のみ。他の DB には触れない
    yield client
    client.close()


@pytest.fixture
def client(redis_db):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def board_id(client):
    return client.post("/api/boards", json={"title": "日本 vs ブラジル"}).json()["id"]
