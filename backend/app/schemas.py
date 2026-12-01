from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Cycle = Literal["monthly", "yearly"]

# MySQL の INT 列の最大値。amount がこれを超えると DB エラーで 500 になるため上限を設ける
MAX_AMOUNT = 2_147_483_647


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=255)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8)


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


class SubscriptionIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    amount: int = Field(gt=0, le=MAX_AMOUNT)
    cycle: Cycle
    next_renewal_on: date
    memo: str | None = Field(None, max_length=500)


class SubscriptionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    amount: int | None = Field(None, gt=0, le=MAX_AMOUNT)
    cycle: Cycle | None = None
    next_renewal_on: date | None = None
    memo: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def required_fields_not_null(self):
        for field in ("name", "amount", "cycle", "next_renewal_on"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class SubscriptionOut(SubscriptionIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class Summary(BaseModel):
    monthly_equivalent_total: float
    annual_total: int


class SubscriptionList(BaseModel):
    items: list[SubscriptionOut]
    summary: Summary
