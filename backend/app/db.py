import os
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

# 既定は docker-compose の PostgreSQL（ホストに公開された 5432）。
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://mission:mission@localhost:5432/mission_control"
)
engine = create_engine(
    DATABASE_URL,
    # SQLite はスレッド越しの接続利用を既定で禁止するため（TestClient はスレッドプールで動く）
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


# 日時はアプリサーバーの現地時刻で入れる。ダッシュボードの「当日」「7日以内」も同じ時計で判定するため
# （DB の now() は PostgreSQL と SQLite でタイムゾーンの扱いが違う）
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Initiative(Base):
    __tablename__ = "initiatives"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    area: Mapped[str] = mapped_column(String(20))  # career / sidejob / learning / investment / life / other
    status: Mapped[str] = mapped_column(String(20))  # active / waiting / on_hold / done
    priority: Mapped[str] = mapped_column(String(10))  # high / medium / low
    next_action: Mapped[str | None] = mapped_column(String(500))
    next_action_due: Mapped[date | None] = mapped_column(Date)
    review_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)

    logs: Mapped[list["ProgressLog"]] = relationship(cascade="all, delete-orphan")


class ProgressLog(Base):
    __tablename__ = "progress_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    initiative_id: Mapped[int] = mapped_column(ForeignKey("initiatives.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
