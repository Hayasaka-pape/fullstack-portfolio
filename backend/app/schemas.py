from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# Asia/Tokyo は夏時間が無いので固定 +09:00 と等価（tzdata への依存を避ける）
JST = timezone(timedelta(hours=9), "JST")


def to_utc(value: datetime) -> datetime:
    """入力日時を UTC に正規化する。オフセット無しの入力は JST として解釈する。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=JST)
    return value.astimezone(timezone.utc)


def to_jst(value: datetime) -> datetime:
    """DB の日時を JST で返す。SQLite はオフセットを保持しないため naive は保存時の UTC とみなす。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(JST)


Email = Annotated[
    str,
    Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(str.lower),
]
Name = Annotated[str, Field(min_length=1, max_length=100)]
ShortText = Annotated[str, Field(max_length=100)]
Memo = Annotated[str, Field(max_length=1000)]
Score = Annotated[int, Field(ge=0, le=99)]
WatchType = Literal["現地", "配信", "未観戦"]
KickoffIn = Annotated[datetime, AfterValidator(to_utc)]
KickoffOut = Annotated[datetime, AfterValidator(to_jst)]


class RegisterIn(BaseModel):
    email: Email
    name: Name
    password: Annotated[str, Field(min_length=8, max_length=128)]


class LoginIn(BaseModel):
    email: Annotated[str, Field(max_length=255), AfterValidator(str.lower)]
    password: Annotated[str, Field(max_length=128)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# 更新スキーマ：省略した項目は変更しない（exclude_unset）。default の None は検証されないため、
# null を許す型にしていない項目へ明示的に null を送ると 422 になる。
class TeamIn(BaseModel):
    name: Name
    memo: Memo = ""


class TeamUpdate(BaseModel):
    name: Name = None
    memo: Memo = None


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    memo: str


class MatchIn(BaseModel):
    team_id: int
    opponent: Name
    kickoff_at: KickoffIn
    competition: ShortText = ""
    venue: ShortText = ""
    watch_type: WatchType | None = None
    home_score: Score | None = None
    away_score: Score | None = None
    memo: Memo = ""


class MatchUpdate(BaseModel):
    team_id: int = None
    opponent: Name = None
    kickoff_at: KickoffIn = None
    competition: ShortText = None
    venue: ShortText = None
    watch_type: WatchType | None = None
    home_score: Score | None = None
    away_score: Score | None = None
    memo: Memo = None


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    team_id: int
    opponent: str
    kickoff_at: KickoffOut
    competition: str
    venue: str
    watch_type: WatchType | None
    home_score: int | None
    away_score: int | None
    memo: str
