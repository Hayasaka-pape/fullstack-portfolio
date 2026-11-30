from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

Status = Literal["todo", "doing", "done"]
Priority = Literal["low", "medium", "high"]
# Emails are compared case-insensitively: normalize before storing and searching.
Email = Annotated[EmailStr, AfterValidator(str.lower)]
# SQLite drops tzinfo but values are always stored as UTC: attach it on output so POST and GET match.
UTCDateTime = Annotated[
    datetime, AfterValidator(lambda v: v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc))
]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: Email
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, v: str) -> str:
        if len(v.encode()) > 72:  # bcrypt only uses the first 72 bytes
            raise ValueError("password must be at most 72 bytes in UTF-8")
        return v


class LoginIn(BaseModel):
    email: Email
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    name: str


class ProjectIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class ProjectOut(ORM):
    id: int
    name: str
    description: str
    owner_id: int
    created_at: UTCDateTime


class ProjectDetail(ProjectOut):
    members: list[UserOut]


class MemberIn(BaseModel):
    email: Email


class TaskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    status: Status = "todo"
    priority: Priority = "medium"
    assignee_id: int | None = None
    due_date: date | None = None


class TaskUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: Status | None = None
    priority: Priority | None = None
    assignee_id: int | None = None
    due_date: date | None = None


class TaskOut(ORM):
    id: int
    project_id: int
    title: str
    description: str
    status: Status
    priority: Priority
    assignee_id: int | None
    due_date: date | None
    created_by: int
    created_at: UTCDateTime
    updated_at: UTCDateTime


class TaskPage(BaseModel):
    items: list[TaskOut]
    total: int


class CommentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=5000)


class CommentOut(ORM):
    id: int
    task_id: int
    author_id: int
    body: str
    created_at: UTCDateTime
