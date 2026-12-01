from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

JobStatus = Literal["pending", "running", "done", "failed"]
Number = int | float


class JobCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: JobStatus


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    status: JobStatus
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ColumnStats(BaseModel):
    name: str
    count: int
    unique: int
    numeric: bool
    sum: Number | None
    mean: float | None
    min: Number | None
    max: Number | None


class AnalysisResult(BaseModel):
    rows: int
    columns: list[ColumnStats]


class JobDetail(JobSummary):
    result: AnalysisResult | None
