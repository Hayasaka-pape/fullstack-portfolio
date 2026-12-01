import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Base, League, Match, Team, User, engine, get_db
from .schemas import (
    LeagueIn, LeagueOut, LoginIn, MatchIn, MatchOut, MatchPatch, RegisterIn,
    TableRow, TeamDetailOut, TeamIn, TeamOut, TokenOut, UserOut,
)

JWT_SECRET = os.environ["JWT_SECRET"]  # 既定値は持たせない。未設定なら起動しない
TOKEN_TTL = timedelta(hours=12)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Football Stats", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


# ---------- 認証 ----------

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000).hex()
    return hmac.compare_digest(candidate, digest)


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if cred is None:
        raise HTTPException(401, "not authenticated")
    try:
        user_id = int(jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "invalid token")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "invalid token")
    return user


@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "email already registered")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "invalid email or password")
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    return TokenOut(access_token=jwt.encode({"sub": str(user.id), "exp": exp}, JWT_SECRET, algorithm="HS256"))


# ---------- 所有者チェック（他人のデータは 404 で隠す） ----------

def own_league(league_id: int, user: User, db: Session) -> League:
    league = db.scalar(select(League).where(League.id == league_id, League.user_id == user.id))
    if league is None:
        raise HTTPException(404, "league not found")
    return league


def own_team(team_id: int, user: User, db: Session) -> Team:
    team = db.scalar(
        select(Team).join(League, Team.league_id == League.id)
        .where(Team.id == team_id, League.user_id == user.id)
    )
    if team is None:
        raise HTTPException(404, "team not found")
    return team


def own_match(match_id: int, user: User, db: Session) -> Match:
    match = db.scalar(
        select(Match).join(League, Match.league_id == League.id)
        .where(Match.id == match_id, League.user_id == user.id)
    )
    if match is None:
        raise HTTPException(404, "match not found")
    return match


# ---------- リーグ ----------

@app.get("/api/leagues", response_model=list[LeagueOut])
def list_leagues(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(League).where(League.user_id == user.id).order_by(League.id)).all()


@app.post("/api/leagues", response_model=LeagueOut, status_code=201)
def create_league(body: LeagueIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    league = League(user_id=user.id, name=body.name)
    db.add(league)
    db.commit()
    return league


@app.delete("/api/leagues/{league_id}", status_code=204)
def delete_league(league_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_league(league_id, user, db))
    db.commit()


# ---------- チーム ----------

@app.get("/api/leagues/{league_id}/teams", response_model=list[TeamOut])
def list_teams(league_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_league(league_id, user, db)
    return db.scalars(select(Team).where(Team.league_id == league_id).order_by(Team.name)).all()


def save_team(team: Team, db: Session) -> Team:
    db.add(team)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "team name already exists in this league")
    return team


@app.post("/api/leagues/{league_id}/teams", response_model=TeamOut, status_code=201)
def create_team(league_id: int, body: TeamIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_league(league_id, user, db)
    return save_team(Team(league_id=league_id, name=body.name), db)


@app.patch("/api/teams/{team_id}", response_model=TeamOut)
def update_team(team_id: int, body: TeamIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    team = own_team(team_id, user, db)
    team.name = body.name
    return save_team(team, db)


@app.delete("/api/teams/{team_id}", status_code=204)
def delete_team(team_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_team(team_id, user, db))  # このチームの試合は FK の ON DELETE CASCADE で消える
    db.commit()


@app.get("/api/teams/{team_id}", response_model=TeamDetailOut)
def get_team(team_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    team = own_team(team_id, user, db)
    matches = db.scalars(
        select(Match).where(or_(Match.home_team_id == team_id, Match.away_team_id == team_id))
        .order_by(Match.played_on, Match.id)
    ).all()
    return TeamDetailOut(id=team.id, league_id=team.league_id, name=team.name, matches=matches)


# ---------- 試合 ----------

def check_match_teams(league_id: int, home_team_id: int, away_team_id: int, db: Session) -> None:
    if home_team_id == away_team_id:
        raise HTTPException(422, "home and away team must differ")
    count = db.scalar(
        select(func.count()).select_from(Team)
        .where(Team.league_id == league_id, Team.id.in_([home_team_id, away_team_id]))
    )
    if count != 2:
        raise HTTPException(422, "teams must belong to this league")


@app.get("/api/leagues/{league_id}/matches", response_model=list[MatchOut])
def list_matches(league_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_league(league_id, user, db)
    return db.scalars(
        select(Match).where(Match.league_id == league_id).order_by(Match.played_on.desc(), Match.id.desc())
    ).all()


@app.post("/api/leagues/{league_id}/matches", response_model=MatchOut, status_code=201)
def create_match(league_id: int, body: MatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_league(league_id, user, db)
    check_match_teams(league_id, body.home_team_id, body.away_team_id, db)
    match = Match(league_id=league_id, **body.model_dump())
    db.add(match)
    db.commit()
    return match


@app.patch("/api/matches/{match_id}", response_model=MatchOut)
def update_match(match_id: int, body: MatchPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    match = own_match(match_id, user, db)
    changes = body.model_dump(exclude_unset=True)
    if None in changes.values():
        raise HTTPException(422, "fields must not be null")
    check_match_teams(
        match.league_id,
        changes.get("home_team_id", match.home_team_id),
        changes.get("away_team_id", match.away_team_id),
        db,
    )
    for key, value in changes.items():
        setattr(match, key, value)
    db.commit()
    return match


@app.delete("/api/matches/{match_id}", status_code=204)
def delete_match(match_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_match(match_id, user, db))
    db.commit()


# ---------- 順位表（集計・並び替え・順位付けはすべて DB 側） ----------

STANDINGS_SQL = text("""
WITH results AS (
    SELECT home_team_id AS team_id, home_score AS gf, away_score AS ga
      FROM matches WHERE league_id = :league_id
    UNION ALL
    SELECT away_team_id AS team_id, away_score AS gf, home_score AS ga
      FROM matches WHERE league_id = :league_id
),
stats AS (
    SELECT t.id AS team_id,
           t.name AS team_name,
           COUNT(r.team_id) AS played,
           COALESCE(SUM(CASE WHEN r.gf > r.ga THEN 1 ELSE 0 END), 0) AS won,
           COALESCE(SUM(CASE WHEN r.gf = r.ga THEN 1 ELSE 0 END), 0) AS drawn,
           COALESCE(SUM(CASE WHEN r.gf < r.ga THEN 1 ELSE 0 END), 0) AS lost,
           COALESCE(SUM(r.gf), 0) AS goals_for,
           COALESCE(SUM(r.ga), 0) AS goals_against
      FROM teams t
      LEFT JOIN results r ON r.team_id = t.id
     WHERE t.league_id = :league_id
     GROUP BY t.id, t.name
),
scored AS (
    SELECT stats.*,
           goals_for - goals_against AS goal_diff,
           won * 3 + drawn AS points
      FROM stats
)
SELECT ROW_NUMBER() OVER (
           -- 並び順の仕様：勝点 → 得失点差 → 総得点 → チーム名
           ORDER BY points DESC, goal_diff DESC, goals_for DESC, team_name ASC
       ) AS position,
       team_id, team_name, played, won, drawn, lost,
       goals_for, goals_against, goal_diff, points
  FROM scored
 ORDER BY position
""")


@app.get("/api/leagues/{league_id}/table", response_model=list[TableRow])
def league_table(league_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_league(league_id, user, db)
    return db.execute(STANDINGS_SQL, {"league_id": league_id}).mappings().all()
