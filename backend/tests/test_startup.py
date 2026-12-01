"""Redis が落ちていてもアプリが起動する（lifespan の ping 失敗が致命傷にならない）ことを確認する。

別プロセスで実行する。REDIS_URL は import 時にモジュール定数として読まれるため、
同一プロセス内での差し替えでは検証にならない。
"""

import os
import subprocess
import sys
import tempfile

STARTUP_CHECK = """
import os
os.environ["DATABASE_URL"] = os.environ["CHECK_DB_URL"]
os.environ["REDIS_URL"] = "redis://127.0.0.1:6399"
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    r = client.get("/api/boards")
    assert r.status_code == 200, r.status_code
    print("STARTUP-OK")
"""


def test_startup_does_not_stop_when_redis_is_down():
    db_path = os.path.join(tempfile.mkdtemp(), "startup.db")
    env = dict(os.environ, CHECK_DB_URL=f"sqlite:///{db_path}")
    backend_dir = os.path.join(os.path.dirname(__file__), "..")
    proc = subprocess.run(
        [sys.executable, "-c", STARTUP_CHECK],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=backend_dir,
        env=env,
    )
    assert "STARTUP-OK" in proc.stdout, proc.stdout + proc.stderr
