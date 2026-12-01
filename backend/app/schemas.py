from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str


class LeagueIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class LeagueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    league_id: int
    name: str


class MatchIn(BaseModel):
    home_team_id: int
    away_team_id: int
    home_score: int = Field(ge=0, le=99)
    away_score: int = Field(ge=0, le=99)
    played_on: date


class MatchPatch(BaseModel):
    home_team_id: int | None = None
    away_team_id: int | None = None
    home_score: int | None = Field(default=None, ge=0, le=99)
    away_score: int | None = Field(default=None, ge=0, le=99)
    played_on: date | None = None


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    league_id: int
    home_team_id: int
    away_team_id: int
    home_score: int
    away_score: int
    played_on: date


class TeamDetailOut(TeamOut):
    matches: list[MatchOut]


class TableRow(BaseModel):
    position: int
    team_id: int
    team_name: str
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_diff: int
    points: int
