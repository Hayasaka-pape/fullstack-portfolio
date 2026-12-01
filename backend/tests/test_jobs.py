import csv
import io
from pathlib import Path

import pytest

SAMPLE_CSV = """name,price,qty,note
apple,100,3,fresh
banana,250.5,1,
cherry,80,4,fresh
durian,n/a,2,rare
"""


def columns_by_name(result: dict) -> dict:
    return {c["name"]: c for c in result["columns"]}


def test_upload_runs_job_to_done_with_correct_stats(client, upload):
    res = upload(SAMPLE_CSV)
    assert res.status_code == 202
    created = res.json()
    # eager モードではレスポンスを返す時点でタスクが実行済み
    assert created["status"] == "done"

    job = client.get(f"/api/jobs/{created['id']}").json()
    assert job["status"] == "done"
    assert job["filename"] == "data.csv"
    assert job["error"] is None
    assert job["finished_at"] is not None

    result = job["result"]
    assert result["rows"] == 4
    cols = columns_by_name(result)
    assert list(cols) == ["name", "price", "qty", "note"]

    # "n/a" を含むが 4 件中 3 件が数値なので数値列。数値として読めた値だけで計算する
    assert cols["price"] == {
        "name": "price", "count": 4, "unique": 4, "numeric": True,
        "sum": 430.5, "mean": 143.5, "min": 80, "max": 250.5,
    }
    assert cols["qty"] == {
        "name": "qty", "count": 4, "unique": 4, "numeric": True,
        "sum": 10, "mean": 2.5, "min": 1, "max": 4,
    }
    assert cols["name"] == {
        "name": "name", "count": 4, "unique": 4, "numeric": False,
        "sum": None, "mean": None, "min": None, "max": None,
    }
    # 空セルは件数・ユニーク数に入れない
    assert cols["note"]["count"] == 3
    assert cols["note"]["unique"] == 2
    assert cols["note"]["numeric"] is False


def test_job_is_running_while_analyzing(client, upload, monkeypatch):
    from sqlalchemy import select

    from app import tasks
    from app.db import SessionLocal
    from app.models import Job

    statuses_during_analysis = []
    real_analyze = tasks.analyze_csv_file

    def spy(path):
        with SessionLocal() as db:
            statuses_during_analysis.extend(db.scalars(select(Job.status)))
        return real_analyze(path)

    monkeypatch.setattr(tasks, "analyze_csv_file", spy)
    job_id = upload(SAMPLE_CSV).json()["id"]
    assert statuses_during_analysis == ["running"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "done"


def test_uploaded_file_is_saved(client, upload):
    from app.main import UPLOAD_DIR

    upload(SAMPLE_CSV)
    saved = list(Path(UPLOAD_DIR).glob("*.csv"))
    assert any(p.read_text(encoding="utf-8") == SAMPLE_CSV for p in saved)


def test_half_numeric_column_is_not_numeric(client, upload):
    job_id = upload("v\n1\nx\n").json()["id"]
    col = client.get(f"/api/jobs/{job_id}").json()["result"]["columns"][0]
    assert col["numeric"] is False
    assert col["sum"] is None


def test_bom_and_japanese_header(client, upload):
    job_id = upload("﻿商品,金額\nA,1200\nB,800\n".encode("utf-8")).json()["id"]
    cols = columns_by_name(client.get(f"/api/jobs/{job_id}").json()["result"])
    assert cols["金額"]["sum"] == 2000
    assert cols["金額"]["mean"] == 1000


@pytest.mark.parametrize("content", [b"", b"  \n\n"])
def test_empty_file_is_422(client, upload, content):
    res = upload(content)
    assert res.status_code == 422
    assert "detail" in res.json()
    assert client.get("/api/jobs").json() == []


def test_non_csv_file_is_422(client, upload):
    res = upload("a,b\n1,2\n", filename="data.txt")
    assert res.status_code == 422
    assert "CSV" in res.json()["detail"]


def test_missing_file_is_422(client):
    res = client.post("/api/jobs")
    assert res.status_code == 422
    assert "detail" in res.json()


@pytest.mark.parametrize(
    ("content", "expected_error"),
    [
        (b"a,b\n1,2\n3\n", "3 行目の列数が 1 です"),
        (b'a,b\n"x"y,1\n', "CSV として解析できません"),
        ("a,b\nあ,1\n".encode("shift_jis"), "UTF-8"),
        (b"a,b\n", "データ行がありません"),
    ],
)
def test_broken_csv_fails_and_keeps_error(client, upload, content, expected_error):
    res = upload(content)
    assert res.status_code == 202
    job = client.get(f"/api/jobs/{res.json()['id']}").json()
    assert job["status"] == "failed"
    assert expected_error in job["error"]
    assert job["result"] is None
    assert job["finished_at"] is not None


def test_unexpected_error_fails_job(client, upload, monkeypatch):
    from app import tasks

    def boom(path):
        raise RuntimeError("boom")

    monkeypatch.setattr(tasks, "analyze_csv_file", boom)
    job = client.get(f"/api/jobs/{upload(SAMPLE_CSV).json()['id']}").json()
    assert job["status"] == "failed"
    assert "RuntimeError" in job["error"]
    assert job["result"] is None
    assert job["finished_at"] is not None


def test_list_jobs_newest_first(client, upload):
    first = upload(SAMPLE_CSV, filename="first.csv").json()["id"]
    second = upload(b"a,b\n1\n", filename="second.csv").json()["id"]
    jobs = client.get("/api/jobs").json()
    assert [j["id"] for j in jobs] == [second, first]
    assert [j["status"] for j in jobs] == ["failed", "done"]
    assert "result" not in jobs[0]


def test_get_unknown_job_is_404(client):
    res = client.get("/api/jobs/999")
    assert res.status_code == 404
    assert res.json() == {"detail": "ジョブが見つかりません"}


def test_download_result_csv(client, upload):
    job_id = upload(SAMPLE_CSV).json()["id"]
    res = client.get(f"/api/jobs/{job_id}/download")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert f"job-{job_id}-summary.csv" in res.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig"))))
    assert rows == [
        ["column", "count", "unique", "numeric", "sum", "mean", "min", "max"],
        ["name", "4", "4", "False", "", "", "", ""],
        ["price", "4", "4", "True", "430.5", "143.5", "80", "250.5"],
        ["qty", "4", "4", "True", "10", "2.5", "1", "4"],
        ["note", "3", "2", "False", "", "", "", ""],
    ]


def test_download_failed_job_is_409(client, upload):
    job_id = upload(b"a,b\n").json()["id"]
    res = client.get(f"/api/jobs/{job_id}/download")
    assert res.status_code == 409
    assert "failed" in res.json()["detail"]


def test_download_unknown_job_is_404(client):
    assert client.get("/api/jobs/999/download").status_code == 404


def test_download_pending_job_is_409(client):
    from app.db import SessionLocal
    from app.models import Job

    with SessionLocal() as db:
        job = Job(filename="pending.csv", file_path="/tmp/pending.csv", status="pending")
        db.add(job)
        db.commit()
        job_id = job.id
    res = client.get(f"/api/jobs/{job_id}/download")
    assert res.status_code == 409
    assert "pending" in res.json()["detail"]


def test_task_with_missing_job_does_nothing():
    from app.tasks import analyze_csv

    # 存在しないジョブへのタスク投入は、例外にも再集計にもならない
    assert analyze_csv(9999) is None


def test_task_with_done_job_does_not_rerun(client, upload):
    from app.tasks import analyze_csv

    job_id = upload(SAMPLE_CSV).json()["id"]
    assert analyze_csv(job_id) is None
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done"
    assert job["result"]["rows"] == 4


def test_bom_only_file_fails(client, upload):
    job = client.get(f"/api/jobs/{upload(b'\xef\xbb\xbf').json()['id']}").json()
    assert job["status"] == "failed"
    assert "ヘッダー行がありません" in job["error"]


def test_duplicate_column_names_fail(client, upload):
    job = client.get(f"/api/jobs/{upload('a,a\n1,2\n').json()['id']}").json()
    assert job["status"] == "failed"
    assert "列名が重複しています" in job["error"]


def test_underscore_number_is_not_numeric(client, upload):
    job = client.get(f"/api/jobs/{upload('a,b\n1_000,5\n2_000,6\n').json()['id']}").json()
    cols = {c["name"]: c for c in job["result"]["columns"]}
    assert cols["a"]["numeric"] is False
    assert cols["b"]["numeric"] is True


def test_oversized_file_is_413(client, upload, monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 100)
    res = upload(b"x" * 101)
    assert res.status_code == 413


def test_download_escapes_formula_column_names(client, upload):
    job_id = upload("=HYPERLINK(1),b\n1,2\n").json()["id"]
    res = client.get(f"/api/jobs/{job_id}/download")
    assert res.status_code == 200
    rows = list(csv.reader(io.StringIO(res.content.decode("utf-8-sig"))))
    assert rows[1][0] == "'=HYPERLINK(1)"
