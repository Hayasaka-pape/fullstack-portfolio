from datetime import date, datetime
from decimal import Decimal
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


# --- clients ---
class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=500)
    email: str | None = Field(None, max_length=255)


class ClientPatch(NoNullPatch):
    NULLABLE = ("email",)
    name: str | None = Field(None, min_length=1, max_length=200)
    address: str | None = Field(None, min_length=1, max_length=500)
    email: str | None = Field(None, max_length=255)


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    address: str
    email: str | None
    created_at: datetime


# --- invoices ---
Kind = Literal["invoice", "quote"]
Status = Literal["draft", "issued", "paid"]


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    unit_price: int = Field(ge=0, lt=10**12)
    tax_rate: Literal[10, 8]


class ItemOut(BaseModel):
    name: str
    quantity: Decimal
    unit_price: int
    tax_rate: int
    amount: int  # 税抜金額
    tax: int  # 行の消費税（切り捨て）


class InvoiceIn(BaseModel):
    client_id: int
    kind: Kind
    status: Status = "draft"
    issue_date: date
    due_date: date | None = None
    items: list[ItemIn] = Field(min_length=1)


class InvoicePatch(NoNullPatch):
    NULLABLE = ("due_date",)
    client_id: int | None = None
    kind: Kind | None = None
    status: Status | None = None
    issue_date: date | None = None
    due_date: date | None = None
    items: list[ItemIn] | None = Field(None, min_length=1)


class InvoiceOut(BaseModel):
    id: int
    kind: str
    status: str
    issue_date: date
    due_date: date | None
    created_at: datetime
    client: ClientOut
    items: list[ItemOut]
    subtotal: int
    tax: int
    total: int
