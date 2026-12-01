import calendar
import datetime as dt
import hashlib
import hmac
import os
import secrets
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Annotated

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, Checkin, Habit, User, engine, get_db

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
TOKEN_TTL = dt.timedelta(hours=24)
PBKDF2_ITERATIONS = 600_000


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Habit", lifespan=lifespan)
DB = Annotated[Session, Depends(get_db)]


# ---------- schemas ----------

class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=255)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    created_at: dt.datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    memo: str | None = None


class HabitPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    memo: str | None = None


class HabitOut(BaseModel):
    id: int
    name: str
    memo: str | None
    created_at: dt.datetime
    current_streak: int


class CheckinIn(BaseModel):
    date: dt.date | None = None


class CheckinOut(BaseModel):
    habit_id: int
    date: dt.date


class CalendarOut(BaseModel):
    month: str
    dates: list[dt.date]
    count: int


# ---------- auth ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, digest = stored.split("$")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    return hmac.compare_digest(candidate, digest)


def current_user(
    db: DB, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]
) -> User:
    if cred is None:
        raise HTTPException(401, "Not authenticated")
    try:
        user_id = int(jwt.decode(cred.credentials, SECRET_KEY, algorithms=["HS256"])["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(401, "Invalid token")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Invalid token")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@app.post("/api/auth/register", status_code=201, response_model=UserOut)
def register(body: RegisterIn, db: DB):
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: DB):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    exp = dt.datetime.now(dt.timezone.utc) + TOKEN_TTL
    return TokenOut(access_token=jwt.encode({"sub": str(user.id), "exp": exp}, SECRET_KEY, algorithm="HS256"))


# ---------- habits ----------

def calc_streak(dates: set[dt.date], today: dt.date) -> int:
    """今日、または今日が未チェックなら昨日から遡って連続したチェック日数。"""
    day = today if today in dates else today - dt.timedelta(days=1)
    n = 0
    while day in dates:
        n += 1
        day -= dt.timedelta(days=1)
    return n


def own_habit(habit_id: int, user: User, db: Session) -> Habit:
    habit = db.get(Habit, habit_id)
    if habit is None or habit.user_id != user.id:
        raise HTTPException(404, "Habit not found")  # 他人の習慣は存在自体を隠す
    return habit


def habit_out(habit: Habit, dates: set[dt.date]) -> HabitOut:
    return HabitOut(
        id=habit.id, name=habit.name, memo=habit.memo, created_at=habit.created_at,
        current_streak=calc_streak(dates, dt.date.today()),
    )


def checkin_dates(habit_id: int, db: Session) -> set[dt.date]:
    return set(db.scalars(select(Checkin.date).where(Checkin.habit_id == habit_id)))


@app.get("/api/habits", response_model=list[HabitOut])
def list_habits(user: CurrentUser, db: DB):
    habits = db.scalars(select(Habit).where(Habit.user_id == user.id).order_by(Habit.id)).all()
    dates: dict[int, set[dt.date]] = defaultdict(set)
    rows = db.execute(select(Checkin.habit_id, Checkin.date).join(Habit).where(Habit.user_id == user.id))
    for habit_id, day in rows:
        dates[habit_id].add(day)
    return [habit_out(h, dates[h.id]) for h in habits]


@app.post("/api/habits", status_code=201, response_model=HabitOut)
def create_habit(body: HabitIn, user: CurrentUser, db: DB):
    habit = Habit(user_id=user.id, name=body.name, memo=body.memo)
    db.add(habit)
    db.commit()
    return habit_out(habit, set())


@app.get("/api/habits/{habit_id}", response_model=HabitOut)
def get_habit(habit_id: int, user: CurrentUser, db: DB):
    habit = own_habit(habit_id, user, db)
    return habit_out(habit, checkin_dates(habit.id, db))


@app.patch("/api/habits/{habit_id}", response_model=HabitOut)
def update_habit(habit_id: int, body: HabitPatch, user: CurrentUser, db: DB):
    habit = own_habit(habit_id, user, db)
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is None:
        raise HTTPException(422, "name cannot be null")
    for key, value in data.items():
        setattr(habit, key, value)
    db.commit()
    return habit_out(habit, checkin_dates(habit.id, db))


@app.delete("/api/habits/{habit_id}", status_code=204)
def delete_habit(habit_id: int, user: CurrentUser, db: DB):
    habit = own_habit(habit_id, user, db)
    db.execute(delete(Checkin).where(Checkin.habit_id == habit.id))
    db.delete(habit)
    db.commit()
    return Response(status_code=204)


# ---------- checkins ----------

@app.post("/api/habits/{habit_id}/checkins", response_model=CheckinOut)
def create_checkin(habit_id: int, user: CurrentUser, db: DB, body: CheckinIn | None = None):
    habit = own_habit(habit_id, user, db)
    day = (body and body.date) or dt.date.today()
    # 既にあれば何もしない（冪等）。複合PKに対する ON CONFLICT DO NOTHING なので同時POSTでも1件
    db.execute(insert(Checkin).values(habit_id=habit.id, date=day).on_conflict_do_nothing())
    db.commit()
    return CheckinOut(habit_id=habit.id, date=day)


@app.delete("/api/habits/{habit_id}/checkins/{day}", status_code=204)
def delete_checkin(habit_id: int, day: dt.date, user: CurrentUser, db: DB):
    habit = own_habit(habit_id, user, db)
    db.execute(delete(Checkin).where(Checkin.habit_id == habit.id, Checkin.date == day))
    db.commit()
    return Response(status_code=204)


@app.get("/api/habits/{habit_id}/calendar", response_model=CalendarOut)
def get_calendar(
    habit_id: int, user: CurrentUser, db: DB,
    month: Annotated[str, Query(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")],
):
    habit = own_habit(habit_id, user, db)
    year, mon = map(int, month.split("-"))
    first = dt.date(year, mon, 1)
    last = dt.date(year, mon, calendar.monthrange(year, mon)[1])
    dates = db.scalars(
        select(Checkin.date)
        .where(Checkin.habit_id == habit.id, Checkin.date >= first, Checkin.date <= last)
        .order_by(Checkin.date)
    ).all()
    return CalendarOut(month=month, dates=dates, count=len(dates))
