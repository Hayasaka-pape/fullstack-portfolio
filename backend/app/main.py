from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import create_token, current_user, hash_password, verify_password
from .db import Base, Reservation, Resource, User, engine, get_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Booking", lifespan=lifespan)


# ---------- schemas ----------
class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(Out):
    id: int
    email: str
    name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ResourceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)


class ResourceOut(Out):
    id: int
    name: str
    description: str
    created_at: datetime


class ReservationIn(BaseModel):
    resource_id: int
    start_at: datetime
    end_at: datetime

    @field_validator("start_at", "end_at")
    @classmethod
    def to_local_naive(cls, v: datetime) -> datetime:
        # タイムゾーン付きで来たらサーバのローカル時刻に変換して naive で扱う
        return v.astimezone().replace(tzinfo=None) if v.tzinfo else v


class ReservationOut(Out):
    id: int
    resource_id: int
    start_at: datetime
    end_at: datetime
    status: str
    created_at: datetime


class BookedSlotOut(Out):
    """空き確認用。他人の予約を特定できないよう、時間帯だけを返す。"""

    start_at: datetime
    end_at: datetime


# ---------- auth ----------
@app.post("/api/auth/register", status_code=201, response_model=UserOut)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise HTTPException(409, "Email already registered")
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return TokenOut(access_token=create_token(user.id))


# ---------- resources ----------
@app.get("/api/resources", response_model=list[ResourceOut])
def list_resources(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Resource).order_by(Resource.id)).all()


@app.post("/api/resources", status_code=201, response_model=ResourceOut)
def create_resource(body: ResourceIn, _: User = Depends(current_user), db: Session = Depends(get_db)):
    resource = Resource(name=body.name, description=body.description)
    db.add(resource)
    db.commit()
    return resource


def _get_resource(db: Session, resource_id: int) -> Resource:
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(404, "Resource not found")
    return resource


@app.get("/api/resources/{resource_id}", response_model=ResourceOut)
def get_resource(resource_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    return _get_resource(db, resource_id)


@app.get("/api/resources/{resource_id}/reservations", response_model=list[BookedSlotOut])
def resource_reservations(
    resource_id: int,
    day: date = Query(alias="date"),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    _get_resource(db, resource_id)
    day_start = datetime.combine(day, time.min)
    day_end = day_start + timedelta(days=1)
    return db.scalars(
        select(Reservation)
        .where(
            Reservation.resource_id == resource_id,
            Reservation.status == "active",
            Reservation.start_at < day_end,
            day_start < Reservation.end_at,
        )
        .order_by(Reservation.start_at)
    ).all()


# ---------- reservations ----------
@app.post("/api/reservations", status_code=201, response_model=ReservationOut)
def create_reservation(body: ReservationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.end_at <= body.start_at:
        raise HTTPException(422, "end_at must be after start_at")
    if body.start_at < datetime.now():
        raise HTTPException(422, "start_at must be in the future")
    # ここから commit までが1トランザクション（BEGIN IMMEDIATE で書き込みロック済み。db.py 参照）
    _get_resource(db, body.resource_id)
    overlap = db.scalar(
        select(Reservation.id)
        .where(
            Reservation.resource_id == body.resource_id,
            Reservation.status == "active",
            Reservation.start_at < body.end_at,
            body.start_at < Reservation.end_at,
        )
        .limit(1)
    )
    if overlap is not None:
        raise HTTPException(409, "The time slot overlaps an existing reservation")
    reservation = Reservation(
        resource_id=body.resource_id, user_id=user.id, start_at=body.start_at, end_at=body.end_at
    )
    db.add(reservation)
    db.commit()
    return reservation


@app.get("/api/reservations/mine", response_model=list[ReservationOut])
def my_reservations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Reservation).where(Reservation.user_id == user.id).order_by(Reservation.start_at)
    ).all()


@app.delete("/api/reservations/{reservation_id}", status_code=204)
def cancel_reservation(reservation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    reservation = db.get(Reservation, reservation_id)
    if reservation is None or reservation.user_id != user.id:
        raise HTTPException(404, "Reservation not found")  # 他人の予約は存在ごと隠す
    reservation.status = "cancelled"
    db.commit()
    return Response(status_code=204)
