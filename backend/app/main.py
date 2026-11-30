import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal

import jwt
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Base, Client, Invoice, InvoiceItem, SessionLocal, User, engine
from .schemas import (
    ClientIn, ClientOut, ClientPatch, InvoiceIn, InvoiceOut, InvoicePatch, ItemIn, ItemOut,
    LoginIn, RegisterIn, TokenOut, UserOut,
)

JWT_SECRET = os.environ.get("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is required")
TOKEN_TTL = timedelta(hours=24)
PBKDF2_ITERATIONS = 600_000


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Invoice", lifespan=lifespan)


def get_db():
    with SessionLocal() as db:
        yield db


# --- 認証 ---
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, digest = stored.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(actual.hex(), digest)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        user_id = int(jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized
    return user


@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # 同時登録で事前チェックをすり抜けた場合
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    # name は印刷レイアウトの発行者名表示用（フロントがペイロードを読むだけで、認可には使わない）
    payload = {"sub": str(user.id), "name": user.name, "exp": exp}
    return TokenOut(access_token=jwt.encode(payload, JWT_SECRET, "HS256"))


# --- 取引先 ---
def own_client(db: Session, user: User, client_id: int) -> Client:
    client = db.get(Client, client_id)
    if client is None or client.user_id != user.id:
        raise HTTPException(404, "Client not found")
    return client


@app.get("/api/clients", response_model=list[ClientOut])
def list_clients(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Client).where(Client.user_id == user.id).order_by(Client.id)).all()


@app.post("/api/clients", response_model=ClientOut, status_code=201)
def create_client(body: ClientIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    client = Client(user_id=user.id, **body.model_dump())
    db.add(client)
    db.commit()
    return client


@app.get("/api/clients/{client_id}", response_model=ClientOut)
def get_client(client_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return own_client(db, user, client_id)


@app.patch("/api/clients/{client_id}", response_model=ClientOut)
def update_client(
    client_id: int, body: ClientPatch, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    client = own_client(db, user, client_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(client, k, v)
    db.commit()
    return client


@app.delete("/api/clients/{client_id}", status_code=204)
def delete_client(client_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    client = own_client(db, user, client_id)
    if db.scalar(select(Invoice.id).where(Invoice.client_id == client.id).limit(1)):
        raise HTTPException(409, "Client has invoices")
    db.delete(client)
    db.commit()
    return Response(status_code=204)


# --- 請求書 ---
def calc_line(quantity: Decimal, unit_price: Decimal, tax_rate: int) -> tuple[int, int]:
    """行の (税抜金額, 消費税)。どちらも 1 円未満切り捨て。"""
    amount = (quantity * unit_price).to_integral_value(ROUND_FLOOR)
    tax = (amount * tax_rate / 100).to_integral_value(ROUND_FLOOR)
    return int(amount), int(tax)


def invoice_out(inv: Invoice) -> InvoiceOut:
    items = []
    for it in inv.items:
        amount, tax = calc_line(it.quantity, it.unit_price, it.tax_rate)
        items.append(ItemOut(
            name=it.name, quantity=it.quantity, unit_price=int(it.unit_price),
            tax_rate=it.tax_rate, amount=amount, tax=tax,
        ))
    subtotal = sum(i.amount for i in items)
    tax = sum(i.tax for i in items)
    return InvoiceOut(
        id=inv.id, kind=inv.kind, status=inv.status, issue_date=inv.issue_date,
        due_date=inv.due_date, created_at=inv.created_at,
        client=ClientOut.model_validate(inv.client), items=items,
        subtotal=subtotal, tax=tax, total=subtotal + tax,
    )


def build_items(items: list[ItemIn]) -> list[InvoiceItem]:
    return [
        InvoiceItem(name=i.name, quantity=i.quantity, unit_price=Decimal(i.unit_price),
                    tax_rate=i.tax_rate, sort_order=n)
        for n, i in enumerate(items)
    ]


def own_invoice(db: Session, user: User, invoice_id: int) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.user_id != user.id:
        raise HTTPException(404, "Invoice not found")
    return inv


@app.get("/api/invoices", response_model=list[InvoiceOut])
def list_invoices(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Invoice).where(Invoice.user_id == user.id)
        .order_by(Invoice.issue_date.desc(), Invoice.id.desc())
    ).all()
    return [invoice_out(inv) for inv in rows]


@app.post("/api/invoices", response_model=InvoiceOut, status_code=201)
def create_invoice(body: InvoiceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_client(db, user, body.client_id)
    inv = Invoice(
        user_id=user.id, client_id=body.client_id, kind=body.kind, status=body.status,
        issue_date=body.issue_date, due_date=body.due_date, items=build_items(body.items),
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return invoice_out(inv)


@app.get("/api/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return invoice_out(own_invoice(db, user, invoice_id))


@app.patch("/api/invoices/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    invoice_id: int, body: InvoicePatch, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    inv = own_invoice(db, user, invoice_id)
    data = body.model_dump(exclude_unset=True, exclude={"items"})
    if "client_id" in data:
        own_client(db, user, data["client_id"])
    for k, v in data.items():
        setattr(inv, k, v)
    if body.items is not None:
        inv.items = build_items(body.items)  # 品目は全置換（delete-orphan で旧行を削除）
    db.commit()
    db.refresh(inv)
    return invoice_out(inv)


@app.delete("/api/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_invoice(db, user, invoice_id))
    db.commit()
    return Response(status_code=204)
