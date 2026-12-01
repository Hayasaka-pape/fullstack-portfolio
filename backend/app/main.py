import csv
import io
import json
import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import BACKEND_DIR, Base, SessionLocal, engine
from app.models import Job
from app.schemas import JobCreated, JobDetail, JobSummary
from app.tasks import analyze_csv

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", BACKEND_DIR / "uploads"))

# アップロード上限。全体をメモリに読むため、ストリーミングしない代わりに
# サイズで守る。超えたら 413。
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

DOWNLOAD_HEADER = ["column", "count", "unique", "numeric", "sum", "mean", "min", "max"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="CSV Analyzer API", lifespan=lifespan)


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def get_job_or_404(job_id: int, db: Session) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="ジョブが見つかりません")
    return job


@app.post("/api/jobs", status_code=202, response_model=JobCreated)
def create_job(file: UploadFile, db: Session = Depends(get_db)) -> Job:
    filename = file.filename or ""
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="CSV ファイル（拡張子 .csv）をアップロードしてください")
    content = file.file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413, detail="ファイルが大きすぎます（上限 10MB）"
        )
    if not content.strip():
        raise HTTPException(status_code=422, detail="空のファイルはアップロードできません")

    # 保存名は衝突とパス操作を避けるため UUID にし、元のファイル名は表示用に DB へ持つ
    path = UPLOAD_DIR / f"{uuid4().hex}.csv"
    path.write_bytes(content)
    job = Job(filename=filename, file_path=str(path), status="pending")
    db.add(job)
    db.commit()

    # コミット後に投入する（ワーカーが未コミットのジョブを読まないように）
    analyze_csv.delay(job.id)
    db.refresh(job)
    return job


@app.get("/api/jobs", response_model=list[JobSummary])
def list_jobs(db: Session = Depends(get_db)) -> list[Job]:
    return list(db.scalars(select(Job).order_by(Job.id.desc())))


@app.get("/api/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: int, db: Session = Depends(get_db)) -> JobDetail:
    job = get_job_or_404(job_id, db)
    return JobDetail.model_validate(
        {
            **JobSummary.model_validate(job).model_dump(),
            "result": json.loads(job.result) if job.result else None,
        }
    )


def _download_cell(name: str) -> str:
    # CSV インジェクション対策。Excel で開く前提で BOM を付けているため、
    # 数式として解釈される文字で始まる列名は ' を付けて無害化する。
    return f"'{name}" if name[:1] in ("=", "+", "-", "@", "\t", "\r") else name


@app.get("/api/jobs/{job_id}/download")
def download_result(job_id: int, db: Session = Depends(get_db)) -> Response:
    job = get_job_or_404(job_id, db)
    if job.status != "done":
        raise HTTPException(status_code=409, detail=f"ジョブが完了していません（status: {job.status}）")

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(DOWNLOAD_HEADER)
    for col in json.loads(job.result)["columns"]:
        writer.writerow(
            [_download_cell(col["name"]), col["count"], col["unique"], col["numeric"]]
            + ["" if col[key] is None else col[key] for key in ("sum", "mean", "min", "max")]
        )
    # Excel で日本語の列名が化けないよう BOM 付き UTF-8 で返す
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="job-{job.id}-summary.csv"'},
    )
