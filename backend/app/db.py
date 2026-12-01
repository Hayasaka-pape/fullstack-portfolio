import datetime as dt
import os

from sqlalchemy import ForeignKey, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./habit.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(engine)


@event.listens_for(engine, "connect")
def _enable_foreign_keys(dbapi_conn, _record):
    # SQLite は既定で外部キーを検査しないため明示的に有効化する。
    # 習慣削除とチェックイン書き込みが競合したときに、持ち主のいない
    # チェックインが残る（＋id再利用で別習慣に紛れ込む）のを防ぐ
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[dt.datetime] = mapped_column(default=dt.datetime.now)


class Habit(Base):
    __tablename__ = "habits"
    # autoincrement=True（SQLite AUTOINCREMENT）で削除済み id の再利用を防ぐ。
    # 再利用されると、競合で残った孤児チェックインが別習慣に紛れ込む恐れがある
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    memo: Mapped[str | None]
    created_at: Mapped[dt.datetime] = mapped_column(default=dt.datetime.now)


class Checkin(Base):
    __tablename__ = "checkins"
    # 複合PK (habit_id, date) が「同じ日に2回記録しても1件」をDBレベルで保証する
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id"), primary_key=True)
    date: Mapped[dt.date] = mapped_column(primary_key=True)


def get_db():
    with SessionLocal() as db:
        yield db
