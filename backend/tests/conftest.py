import os
import tempfile
from pathlib import Path

# app を import する前に、テスト用の DB・アップロード先・eager モードを設定する
_tmp = Path(tempfile.mkdtemp(prefix="csv-analyzer-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["UPLOAD_DIR"] = str(_tmp / "uploads")
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def upload(client):
    def _upload(content: bytes | str, filename: str = "data.csv"):
        if isinstance(content, str):
            content = content.encode("utf-8")
        return client.post("/api/jobs", files={"file": (filename, content, "text/csv")})

    return _upload
