import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

import jwt
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import Application, Base, User, engine, get_db

SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
TOKEN_TTL = timedelta(days=1)

Status = Literal["applied", "screening", "interview", "result"]
Outcome = Literal["offer", "rejected", "withdrawn"]
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Job Tracker", lifespan=lifespan)


# ---------- schemas ----------

class RegisterIn(BaseModel):
    email: Email
    name: Text100
    password: Annotated[str, Field(min_length=8, max_length=128)]


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ApplicationIn(BaseModel):
    company: Text200
    role: Text200
    source: Text100
    status: Status = "applied"
    outcome: Outcome | None = None
    interview_at: datetime | None = None
    applied_on: date
    memo: str = ""


class ApplicationPatch(BaseModel):
    # 必須列は「省略可・null 不可」：型を非 Optional にし、既定値 None は検証されないことを利用
    company: Text200 = None
    role: Text200 = None
    source: Text100 = None
    status: Status = None
    outcome: Outcome | None = None
    interview_at: datetime | None = None
    applied_on: date = None
    memo: str = None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company: str
    role: str
    source: str
    status: Status
    outcome: Outcome | None
    interview_at: datetime | None
    applied_on: date
    memo: str
    created_at: datetime
    updated_at: datetime


# ---------- auth ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(actual.hex(), digest)


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(401, "認証が必要です", headers={"WWW-Authenticate": "Bearer"})
    if cred is None:
        raise unauthorized
    try:
        user_id = int(jwt.decode(cred.credentials, SECRET_KEY, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "このメールアドレスは登録済みです")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "メールアドレスまたはパスワードが違います")
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    return TokenOut(access_token=jwt.encode({"sub": str(user.id), "exp": exp}, SECRET_KEY, algorithm="HS256"))


# ---------- applications ----------

def get_own(app_id: int, user: User, db: Session) -> Application:
    item = db.get(Application, app_id)
    if item is None or item.user_id != user.id:  # 他人のデータは存在しないものとして 404
        raise HTTPException(404, "応募が見つかりません")
    return item


def normalize_outcome(item: Application, outcome_sent: bool) -> None:
    # outcome は status=result のときだけ意味を持つ
    if item.status != "result":
        if outcome_sent and item.outcome is not None:
            raise HTTPException(422, "outcome は status が result のときのみ指定できます")
        item.outcome = None


@app.get("/api/applications", response_model=list[ApplicationOut])
def list_applications(
    status: Status | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Application).where(Application.user_id == user.id)
    if status:
        q = q.where(Application.status == status)
    return db.scalars(q.order_by(Application.updated_at.desc(), Application.id.desc())).all()


@app.post("/api/applications", response_model=ApplicationOut, status_code=201)
def create_application(body: ApplicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = Application(user_id=user.id, **body.model_dump())
    normalize_outcome(item, body.outcome is not None)
    db.add(item)
    db.commit()
    return item


@app.get("/api/applications/{app_id}", response_model=ApplicationOut)
def get_application(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_own(app_id, user, db)


@app.patch("/api/applications/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int, body: ApplicationPatch, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    item = get_own(app_id, user, db)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(item, key, value)
    normalize_outcome(item, "outcome" in changes)
    db.commit()
    return item


@app.delete("/api/applications/{app_id}", status_code=204)
def delete_application(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(get_own(app_id, user, db))
    db.commit()
    return Response(status_code=204)
