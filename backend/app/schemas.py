from datetime import date, datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class NoNullPatch(BaseModel):
    """PATCH 用。省略は「変更なし」、明示的 null は NULLABLE に挙げた項目だけ許す。"""

    NULLABLE: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode="after")
    def _reject_null(self):
        for k in self.model_fields_set:
            if getattr(self, k) is None and k not in self.NULLABLE:
                raise ValueError(f"{k} cannot be null")
        return self


# --- auth ---
class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class RegisterIn(LoginIn):
    name: str = Field(min_length=1, max_length=100)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- initiatives ---
Area = Literal["career", "sidejob", "learning", "investment", "life", "other"]
Status = Literal["active", "waiting", "on_hold", "done"]
Priority = Literal["high", "medium", "low"]


class InitiativeIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    area: Area
    status: Status = "active"
    priority: Priority = "medium"
    next_action: str | None = Field(None, max_length=500)
    next_action_due: date | None = None
    review_on: date | None = None


class InitiativePatch(NoNullPatch):
    NULLABLE = ("next_action", "next_action_due", "review_on")
    title: str | None = Field(None, min_length=1, max_length=200)
    area: Area | None = None
    status: Status | None = None
    priority: Priority | None = None
    next_action: str | None = Field(None, max_length=500)
    next_action_due: date | None = None
    review_on: date | None = None


class InitiativeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    area: str
    status: str
    priority: str
    next_action: str | None
    next_action_due: date | None
    review_on: date | None
    created_at: datetime
    updated_at: datetime


# --- progress logs ---
class LogIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    body: str
    created_at: datetime


# --- dashboard ---
class DashboardOut(BaseModel):
    today: date
    status_counts: dict[str, int]
    area_counts: dict[str, int]
    overdue_actions: list[InitiativeOut]  # done 以外で next_action_due < 当日
    overdue_reviews: list[InitiativeOut]  # done 以外で review_on < 当日
    recent: list[InitiativeOut]  # updated_at が直近7日以内、新しい順
