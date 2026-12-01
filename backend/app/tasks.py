import json
import os
from pathlib import Path

from celery import Celery

from app.analyzer import AnalysisError, analyze_csv_file
from app.db import SessionLocal
from app.models import Job, utcnow

# 状態と結果は jobs テーブルに持つので、Celery の結果バックエンドは使わない
celery_app = Celery("csv_analyzer", broker=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"))
# テストではワーカーを立てずに同期実行する（CELERY_TASK_ALWAYS_EAGER=1）
celery_app.conf.task_always_eager = os.getenv("CELERY_TASK_ALWAYS_EAGER") == "1"


@celery_app.task(name="analyze_csv", ignore_result=True)
def analyze_csv(job_id: int) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        # 存在しないジョブや処理済みのジョブへの再投入は何もしない（冪等性）。
        # 再投入の例：手動での再投入、acks_late への変更後の再配送。
        if job is None or job.status != "pending":
            return
        job.status = "running"
        db.commit()

        try:
            result = analyze_csv_file(Path(job.file_path))
        except AnalysisError as e:
            job.status = "failed"
            job.error = str(e)
        except Exception as e:
            # 想定外の例外でもジョブを running のまま残さず、必ず終端状態にする
            job.status = "failed"
            job.error = f"集計中に予期しないエラーが発生しました: {type(e).__name__}"
        else:
            job.status = "done"
            job.result = json.dumps(result, ensure_ascii=False)
        job.finished_at = utcnow()
        db.commit()
