import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'csv_analyzer.db'}")

# check_same_thread=False は、FastAPI の同期エンドポイントがスレッドプールで
# セッションを使うため（1プロセス内のスレッドの話）。
# API プロセスとワーカープロセスが同じ SQLite ファイルを共有するため、
# 書き込み競合に備えて WAL とロック待ち（busy_timeout）を設定する。
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

if DATABASE_URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.close()


SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    pass
