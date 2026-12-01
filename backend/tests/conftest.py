import os
import tempfile

import pytest

_db_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_db_dir.name}/test.db"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def gql():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:

        def post(query: str, **variables):
            res = client.post("/graphql", json={"query": query, "variables": variables})
            assert res.status_code == 200
            return res.json()

        yield post
