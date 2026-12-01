import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

import jwt
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, Match, Team, User, engine, get_db
from app.schemas import (
    LoginIn,
    MatchIn,
    MatchOut,
    MatchUpdate,
    RegisterIn,
    TeamIn,
    TeamOut,
    TeamUpdate,
    TokenOut,
    UserOut,
)

JWT_SECRET = os.environ["JWT_SECRET"]  # 既定値は置かない。未設定なら起動しない
TOKEN_TTL = timedelta(hours=24)
PBKDF2_ITERATIONS = 200_000


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Matchday", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex = stored.split("$", 1)[0]
    return hmac.compare_digest(hash_password(password, bytes.fromhex(salt_hex)), stored)


def current_user(
    db: DB, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "認証が必要です", headers={"WWW-Authenticate": "Bearer"}
    )
    if cred is None:
        raise unauthorized
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    if user is None:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def get_owned(db: Session, model: type[Team] | type[Match], obj_id: int, user: User):
    """本人のレコードだけを返す。他人のものは存在しないのと同じく 404 にする。"""
    obj = db.get(model, obj_id)
    if obj is None or obj.user_id != user.id:
        label = "チーム" if model is Team else "試合"
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{label}が見つかりません")
    return obj


# ---- 認証 ----


@app.post("/api/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: DB):
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "このメールアドレスは登録済みです")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: DB):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "メールアドレスまたはパスワードが違います"
        )
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    token = jwt.encode({"sub": str(user.id), "exp": exp}, JWT_SECRET, algorithm="HS256")
    return TokenOut(access_token=token)


# ---- チーム ----


@app.get("/api/teams", response_model=list[TeamOut])
def list_teams(user: CurrentUser, db: DB):
    return db.scalars(select(Team).where(Team.user_id == user.id).order_by(Team.id)).all()


@app.post("/api/teams", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(body: TeamIn, user: CurrentUser, db: DB):
    team = Team(user_id=user.id, **body.model_dump())
    db.add(team)
    db.commit()
    return team


@app.get("/api/teams/{team_id}", response_model=TeamOut)
def get_team(team_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Team, team_id, user)


@app.patch("/api/teams/{team_id}", response_model=TeamOut)
def update_team(team_id: int, body: TeamUpdate, user: CurrentUser, db: DB):
    team = get_owned(db, Team, team_id, user)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(team, key, value)
    db.commit()
    return team


@app.delete("/api/teams/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(team_id: int, user: CurrentUser, db: DB):
    team = get_owned(db, Team, team_id, user)
    # 観戦記録を巻き添えで消さないよう、試合が残っているチームは削除させない
    if db.scalar(select(Match.id).where(Match.team_id == team.id).limit(1)) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "試合が登録されているチームは削除できません"
        )
    db.delete(team)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- 試合（観戦記録を含む） ----


@app.get("/api/matches", response_model=list[MatchOut])
def list_matches(
    user: CurrentUser,
    db: DB,
    when: Literal["upcoming", "past"] | None = None,
    team_id: int | None = None,
):
    query = select(Match).where(Match.user_id == user.id)
    if team_id is not None:
        # 他人のチーム・存在しないチームでの絞り込みは 404（空配列でごまかさない）
        get_owned(db, Team, team_id, user)
        query = query.where(Match.team_id == team_id)
    now = datetime.now(timezone.utc)
    if when == "upcoming":
        query = query.where(Match.kickoff_at > now)
    elif when == "past":
        query = query.where(Match.kickoff_at <= now)
    order = Match.kickoff_at.desc() if when == "past" else Match.kickoff_at.asc()
    return db.scalars(query.order_by(order, Match.id)).all()


@app.post("/api/matches", response_model=MatchOut, status_code=status.HTTP_201_CREATED)
def create_match(body: MatchIn, user: CurrentUser, db: DB):
    get_owned(db, Team, body.team_id, user)
    match = Match(user_id=user.id, **body.model_dump())
    db.add(match)
    db.commit()
    return match


@app.get("/api/matches/{match_id}", response_model=MatchOut)
def get_match(match_id: int, user: CurrentUser, db: DB):
    return get_owned(db, Match, match_id, user)


@app.patch("/api/matches/{match_id}", response_model=MatchOut)
def update_match(match_id: int, body: MatchUpdate, user: CurrentUser, db: DB):
    match = get_owned(db, Match, match_id, user)
    changes = body.model_dump(exclude_unset=True)
    if "team_id" in changes:
        get_owned(db, Team, changes["team_id"], user)
    for key, value in changes.items():
        setattr(match, key, value)
    db.commit()
    return match


@app.delete("/api/matches/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_match(match_id: int, user: CurrentUser, db: DB):
    db.delete(get_owned(db, Match, match_id, user))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
