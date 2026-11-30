from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal["pending", "shipped", "completed"]

# 金額・数量の上限は SQLite の INTEGER 範囲を超える入力で 500 にならないための防御
MAX_AMOUNT = 1_000_000_000
MAX_QUANTITY = 10_000


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+$")
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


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


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    price: int = Field(ge=0, le=MAX_AMOUNT)
    stock: int = Field(ge=0, le=MAX_AMOUNT)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    price: int
    stock: int
    created_at: datetime


class CartAddIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class CartUpdateIn(BaseModel):
    quantity: int = Field(ge=0, le=MAX_QUANTITY)  # 0 は行削除


class CartItemOut(BaseModel):
    product_id: int
    name: str
    price: int
    quantity: int
    subtotal: int


class CartOut(BaseModel):
    items: list[CartItemOut]
    total: int


class OrderItemOut(BaseModel):
    product_id: int
    product_name: str
    quantity: int
    unit_price: int
    subtotal: int


class OrderOut(BaseModel):
    id: int
    status: OrderStatus
    total_amount: int
    created_at: datetime
    items: list[OrderItemOut]


class StatusIn(BaseModel):
    status: OrderStatus


class StatusOut(BaseModel):
    # 他人の注文も変更できるため、明細・合計は返さない
    id: int
    status: OrderStatus
