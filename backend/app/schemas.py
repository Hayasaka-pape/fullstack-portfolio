from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

# SQLite はタイムゾーンを保存しないため、読み出した naive な日時を UTC として返す
UtcDatetime = Annotated[
    datetime, AfterValidator(lambda v: v if v.tzinfo else v.replace(tzinfo=timezone.utc))
]


class BoardCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    memo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class BoardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    memo: str
    created_at: UtcDatetime


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    body: str
    created_at: UtcDatetime


class BoardDetail(BoardOut):
    comments: list[CommentOut]
