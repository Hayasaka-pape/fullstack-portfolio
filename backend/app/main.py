import csv
import datetime as dt
import io
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import create_token, current_user, get_db, hash_password, verify_password
from .models import Base, Category, Expense, User, engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # Alembic は使わない（仕様）
    yield


app = FastAPI(title="Expense", lifespan=lifespan)

MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


# ---------- schemas ----------
class Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(Model):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(Model):
    email: str
    password: str


class UserOut(Model):
    id: int
    email: str
    name: str


class TokenOut(Model):
    access_token: str
    token_type: str = "bearer"


class CategoryIn(Model):
    model_config = ConfigDict(str_strip_whitespace=True)  # " 食費" と "食費" を同一扱いにする
    name: str = Field(min_length=1, max_length=50)


class CategoryOut(Model):
    id: int
    name: str


class ExpenseIn(Model):
    amount: int = Field(gt=0, le=100_000_000)  # 上限なしだと INSERT や月次 SUM が 64bit を超えて 500 になる
    date: dt.date
    category_id: int
    memo: str | None = Field(None, max_length=200)


class ExpenseUpdate(Model):
    amount: int | None = Field(None, gt=0, le=100_000_000)
    date: dt.date | None = None
    category_id: int | None = None
    memo: str | None = Field(None, max_length=200)


class ExpenseOut(Model):
    id: int
    amount: int
    date: dt.date
    category_id: int
    memo: str | None


class CategoryTotal(Model):
    category_id: int
    name: str
    total: int
    count: int


class PreviousMonth(Model):
    month: str
    total: int
    diff: int
    change_rate: float  # %（小数1桁）


class SummaryOut(Model):
    month: str
    total: int
    count: int
    by_category: list[CategoryTotal]
    previous: PreviousMonth | None


# ---------- helpers ----------
def month_range(month: str) -> tuple[dt.date, dt.date]:
    """月初以上・翌月初未満の半開区間 [start, end) を返す。"""
    y, m = map(int, month.split("-"))
    start = dt.date(y, m, 1)
    end = dt.date(y + 1, 1, 1) if m == 12 else dt.date(y, m + 1, 1)
    return start, end


def owned(db: Session, model, obj_id: int, user: User):
    """本人の行だけ返す。他人の行も存在しない行も同じ 404 にして存在を隠す。"""
    obj = db.get(model, obj_id)
    if obj is None or obj.user_id != user.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


# ---------- auth ----------
@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return TokenOut(access_token=create_token(user.id))


# ---------- categories ----------
@app.get("/api/categories", response_model=list[CategoryOut])
def list_categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Category).where(Category.user_id == user.id).order_by(Category.name)).all()


@app.post("/api/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cat = Category(user_id=user.id, name=body.name)
    db.add(cat)
    try:
        db.commit()  # 重複は UNIQUE(user_id, name) 制約で検出する
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Category already exists")
    return cat


@app.delete("/api/categories/{category_id}", status_code=204)
def delete_category(category_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cat = owned(db, Category, category_id, user)
    if db.scalar(select(Expense.id).where(Expense.category_id == cat.id).limit(1)) is not None:
        raise HTTPException(409, "Category has expenses")
    db.delete(cat)
    try:
        db.commit()  # 確認と削除の間に支出が登録された競合は FK 制約で検出する
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Category has expenses")


# ---------- expenses ----------
@app.get("/api/expenses", response_model=list[ExpenseOut])
def list_expenses(
    month: str | None = Query(None, pattern=MONTH),
    category_id: int | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Expense).where(Expense.user_id == user.id)
    if month:
        start, end = month_range(month)
        q = q.where(Expense.date >= start, Expense.date < end)
    if category_id is not None:
        q = q.where(Expense.category_id == category_id)
    return db.scalars(q.order_by(Expense.date.desc(), Expense.id.desc())).all()


@app.post("/api/expenses", response_model=ExpenseOut, status_code=201)
def create_expense(body: ExpenseIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, Category, body.category_id, user)
    exp = Expense(user_id=user.id, **body.model_dump())
    db.add(exp)
    db.commit()
    return exp


# /api/expenses/{id} より前に定義する（"export" が id として解釈されないように）
@app.get("/api/expenses/export")
def export_expenses(
    month: str = Query(pattern=MONTH),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    start, end = month_range(month)
    rows = db.execute(
        select(Expense.date, Category.name, Expense.amount, Expense.memo)
        .join(Category, Expense.category_id == Category.id)
        .where(Expense.user_id == user.id, Expense.date >= start, Expense.date < end)
        .order_by(Expense.date, Expense.id)
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["date", "category", "amount", "memo"])
    for d, name, amount, memo in rows:
        writer.writerow([d.isoformat(), name, amount, memo or ""])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="expenses-{month}.csv"'},
    )


@app.patch("/api/expenses/{expense_id}", response_model=ExpenseOut)
def update_expense(
    expense_id: int, body: ExpenseUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    exp = owned(db, Expense, expense_id, user)
    data = body.model_dump(exclude_unset=True)
    for key in ("amount", "date", "category_id"):
        if key in data and data[key] is None:
            raise HTTPException(422, f"{key} cannot be null")
    if "category_id" in data:
        owned(db, Category, data["category_id"], user)
    for key, value in data.items():
        setattr(exp, key, value)
    db.commit()
    return exp


@app.delete("/api/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Expense, expense_id, user))
    db.commit()


# ---------- summary ----------
@app.get("/api/summary", response_model=SummaryOut)
def summary(month: str = Query(pattern=MONTH), user: User = Depends(current_user), db: Session = Depends(get_db)):
    start, end = month_range(month)
    prev_start = (start - dt.timedelta(days=1)).replace(day=1)
    in_cur = and_(Expense.date >= start, Expense.date < end)
    in_prev = and_(Expense.date >= prev_start, Expense.date < start)

    # 当月・前月の合計と件数を条件付き SUM / COUNT の 1 クエリで取る
    cur_total, cur_count, prev_total, prev_count = db.execute(
        select(
            func.coalesce(func.sum(case((in_cur, Expense.amount))), 0),
            func.count(case((in_cur, 1))),
            func.coalesce(func.sum(case((in_prev, Expense.amount))), 0),
            func.count(case((in_prev, 1))),
        ).where(Expense.user_id == user.id, Expense.date >= prev_start, Expense.date < end)
    ).one()

    # カテゴリ別合計は GROUP BY + SUM、金額降順
    total_col = func.sum(Expense.amount).label("total")
    by_category = db.execute(
        select(Category.id, Category.name, total_col, func.count(Expense.id))
        .join(Expense, Expense.category_id == Category.id)
        .where(Expense.user_id == user.id, in_cur)
        .group_by(Category.id, Category.name)
        .order_by(total_col.desc(), Category.id)
    ).all()

    previous = None
    if prev_count > 0:
        previous = PreviousMonth(
            month=prev_start.strftime("%Y-%m"),
            total=prev_total,
            diff=cur_total - prev_total,
            change_rate=round((cur_total - prev_total) / prev_total * 100, 1),
        )
    return SummaryOut(
        month=month,
        total=cur_total,
        count=cur_count,
        by_category=[CategoryTotal(category_id=i, name=n, total=t, count=c) for i, n, t, c in by_category],
        previous=previous,
    )
