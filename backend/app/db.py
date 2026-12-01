import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./live_board.db")

# check_same_thread は付けない。SQLAlchemy の SQLite ダイアレクトが
# ファイル DB では既定で False にするため冗長で、PostgreSQL など他の
# ドライバに切り替えたときに起動に失敗する原因になる。
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as db:
        yield db
