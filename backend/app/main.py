import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import get_args
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Base, Initiative, ProgressLog, SessionLocal, User, engine
from .schemas import (
    Area, DashboardOut, InitiativeIn, InitiativeOut, InitiativePatch, LoginIn, LogIn, LogOut,
    RegisterIn, Status, TokenOut, UserOut,
)

JWT_SECRET = os.environ.get("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is required")
if len(JWT_SECRET) < 16:
    raise RuntimeError("JWT_SECRET must be at least 16 characters")
TOKEN_TTL = timedelta(hours=24)
PBKDF2_ITERATIONS = 600_000
RECENT_DAYS = 7

# ダッシュボードの「当日」はこのタイムゾーンの日付で判定する（既定は日本時間）。
# サーバーが UTC でも、日本時間の朝に期限切れアラートが遅れないようにするため。
# created_at / updated_at は UTC のまま（db.py の注記を参照）。
APP_TZ = ZoneInfo(os.getenv("APP_TZ", "Asia/Tokyo"))


def app_today() -> date:
    return datetime.now(APP_TZ).date()


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Mission Control", lifespan=lifespan)


def get_db():
    with SessionLocal() as db:
        yield db


# --- 認証（invoice と同方式） ---
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, digest = stored.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(actual.hex(), digest)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        user_id = int(jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # 同時登録で事前チェックをすり抜けた場合
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    return TokenOut(access_token=jwt.encode({"sub": str(user.id), "exp": exp}, JWT_SECRET, "HS256"))


# --- ダッシュボード（集計とアラート判定は SQL 側） ---
def count_by(db: Session, user: User, column, keys) -> dict[str, int]:
    counts = dict.fromkeys(keys, 0)  # 0 件の区分も返す
    rows = db.execute(
        select(column, func.count()).where(Initiative.user_id == user.id).group_by(column)
    ).all()
    counts.update({key: n for key, n in rows})
    return counts


@app.get("/api/dashboard", response_model=DashboardOut)
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = app_today()  # APP_TZ（既定 Asia/Tokyo）の当日
    mine = select(Initiative).where(Initiative.user_id == user.id)
    open_ = mine.where(Initiative.status != "done")
    return DashboardOut(
        today=today,
        status_counts=count_by(db, user, Initiative.status, get_args(Status)),
        area_counts=count_by(db, user, Initiative.area, get_args(Area)),
        overdue_actions=db.scalars(
            open_.where(Initiative.next_action_due < today).order_by(Initiative.next_action_due, Initiative.id)
        ).all(),
        overdue_reviews=db.scalars(
            open_.where(Initiative.review_on < today).order_by(Initiative.review_on, Initiative.id)
        ).all(),
        recent=db.scalars(
            mine.where(Initiative.updated_at >= datetime.now() - timedelta(days=RECENT_DAYS))
            .order_by(Initiative.updated_at.desc(), Initiative.id.desc())
        ).all(),
    )


# --- 取り組み ---
def own_initiative(db: Session, user: User, initiative_id: int) -> Initiative:
    ini = db.get(Initiative, initiative_id)
    if ini is None or ini.user_id != user.id:
        raise HTTPException(404, "Initiative not found")
    return ini


@app.get("/api/initiatives", response_model=list[InitiativeOut])
def list_initiatives(
    area: Area | None = None,
    status: Status | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Initiative).where(Initiative.user_id == user.id)
    if area:
        q = q.where(Initiative.area == area)
    if status:
        q = q.where(Initiative.status == status)
    return db.scalars(q.order_by(Initiative.updated_at.desc(), Initiative.id.desc())).all()


@app.post("/api/initiatives", response_model=InitiativeOut, status_code=201)
def create_initiative(body: InitiativeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ini = Initiative(user_id=user.id, **body.model_dump())
    db.add(ini)
    db.commit()
    return ini


@app.get("/api/initiatives/{initiative_id}", response_model=InitiativeOut)
def get_initiative(initiative_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return own_initiative(db, user, initiative_id)


@app.patch("/api/initiatives/{initiative_id}", response_model=InitiativeOut)
def update_initiative(
    initiative_id: int, body: InitiativePatch, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    ini = own_initiative(db, user, initiative_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ini, k, v)
    db.commit()
    return ini


@app.delete("/api/initiatives/{initiative_id}", status_code=204)
def delete_initiative(initiative_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_initiative(db, user, initiative_id))  # 進捗ログも cascade で削除
    db.commit()
    return Response(status_code=204)


# --- 進捗ログ（追記と一覧のみ） ---
@app.get("/api/initiatives/{initiative_id}/logs", response_model=list[LogOut])
def list_logs(initiative_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_initiative(db, user, initiative_id)
    return db.scalars(
        select(ProgressLog).where(ProgressLog.initiative_id == initiative_id)
        .order_by(ProgressLog.created_at, ProgressLog.id)
    ).all()


@app.post("/api/initiatives/{initiative_id}/logs", response_model=LogOut, status_code=201)
def add_log(
    initiative_id: int, body: LogIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    ini = own_initiative(db, user, initiative_id)
    log = ProgressLog(initiative_id=ini.id, body=body.body)
    db.add(log)
    ini.updated_at = datetime.now()  # ログ追記も「更新」として直近7日に出す
    db.commit()
    return log
