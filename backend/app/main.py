from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import create_token, get_current_user, hash_password, verify_password
from .db import Base, engine, get_db
from .models import CartItem, Order, OrderItem, Product, User
from .schemas import (
    MAX_QUANTITY,
    CartAddIn,
    CartItemOut,
    CartOut,
    CartUpdateIn,
    LoginIn,
    OrderItemOut,
    OrderOut,
    ProductIn,
    ProductOut,
    RegisterIn,
    StatusIn,
    StatusOut,
    TokenOut,
    UserOut,
)

# 許可するステータス遷移（単方向のみ）
NEXT_STATUS = {"pending": "shipped", "shipped": "completed"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Shop", lifespan=lifespan)


# ---------- 認証 ----------


@app.post("/api/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "このメールアドレスは登録済みです")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # 同時登録で事前チェックをすり抜けた場合
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "このメールアドレスは登録済みです")
    db.refresh(user)
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "メールアドレスまたはパスワードが違います")
    return TokenOut(access_token=create_token(user.id))


# ---------- 商品 ----------


@app.get("/api/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.scalars(select(Product).order_by(Product.id)).all()


@app.get("/api/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "商品が見つかりません")
    return product


@app.post("/api/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    body: ProductIn, _: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    product = Product(**body.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


# ---------- カート ----------


def _cart(db: Session, user: User) -> CartOut:
    rows = db.scalars(
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)
    ).all()
    items = [
        CartItemOut(
            product_id=r.product_id,
            name=r.product.name,
            price=r.product.price,
            quantity=r.quantity,
            subtotal=r.product.price * r.quantity,
        )
        for r in rows
    ]
    return CartOut(items=items, total=sum(i.subtotal for i in items))


def _cart_row(db: Session, user: User, product_id: int) -> CartItem | None:
    return db.scalar(
        select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id)
    )


@app.get("/api/cart", response_model=CartOut)
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _cart(db, user)


@app.post("/api/cart/items", response_model=CartOut)
def add_cart_item(
    body: CartAddIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if db.get(Product, body.product_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "商品が見つかりません")
    row = _cart_row(db, user, body.product_id)
    if row:
        if row.quantity + body.quantity > MAX_QUANTITY:
            raise HTTPException(422, f"カート内の数量は {MAX_QUANTITY} までです")
        row.quantity += body.quantity
    else:
        db.add(CartItem(user_id=user.id, product_id=body.product_id, quantity=body.quantity))
    db.commit()
    return _cart(db, user)


@app.patch("/api/cart/items/{product_id}", response_model=CartOut)
def update_cart_item(
    product_id: int,
    body: CartUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = _cart_row(db, user, product_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "カートにその商品はありません")
    if body.quantity == 0:
        db.delete(row)
    else:
        row.quantity = body.quantity
    db.commit()
    return _cart(db, user)


@app.delete("/api/cart/items/{product_id}", response_model=CartOut)
def delete_cart_item(
    product_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    row = _cart_row(db, user, product_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "カートにその商品はありません")
    db.delete(row)
    db.commit()
    return _cart(db, user)


# ---------- 注文 ----------


def _order_out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        status=order.status,
        total_amount=order.total_amount,
        created_at=order.created_at,
        items=[
            OrderItemOut(
                product_id=i.product_id,
                product_name=i.product.name,
                quantity=i.quantity,
                unit_price=i.unit_price,
                subtotal=i.unit_price * i.quantity,
            )
            for i in order.items
        ],
    )


@app.post("/api/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # product_id 順に処理し、複数行ロックを取る DB へ移行してもデッドロックしにくくする
    rows = db.scalars(
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.product_id)
    ).all()
    if not rows:
        raise HTTPException(422, "カートが空です")

    # ここから commit までが 1 トランザクション（在庫減算・注文作成・カート削除）
    order = Order(user_id=user.id, status="pending", total_amount=0)
    for r in rows:
        product = r.product
        # 条件付き UPDATE：在庫が足りる場合だけ減算する（チェックと減算を 1 文で原子的に行う）
        result = db.execute(
            update(Product)
            .where(Product.id == r.product_id, Product.stock >= r.quantity)
            .values(stock=Product.stock - r.quantity)
        )
        if result.rowcount != 1:
            detail = f"在庫不足のため注文できません：{product.name}（在庫 {product.stock}、注文数 {r.quantity}）"
            db.rollback()  # それまでに減算した他商品の在庫も含めて全て取り消す
            raise HTTPException(status.HTTP_409_CONFLICT, detail)
        order.items.append(
            OrderItem(product_id=r.product_id, quantity=r.quantity, unit_price=product.price)
        )
        order.total_amount += product.price * r.quantity

    db.add(order)
    db.execute(delete(CartItem).where(CartItem.id.in_([r.id for r in rows])))
    db.commit()
    return _order_out(order)


@app.get("/api/orders", response_model=list[OrderOut])
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
    ).all()
    return [_order_out(o) for o in orders]


@app.get("/api/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        # 他人の注文は存在自体を明かさないため 403 ではなく 404
        raise HTTPException(status.HTTP_404_NOT_FOUND, "注文が見つかりません")
    return _order_out(order)


@app.patch("/api/orders/{order_id}/status", response_model=StatusOut)
def update_order_status(
    order_id: int,
    body: StatusIn,
    _: User = Depends(get_current_user),  # ロールは作らない：ログイン済みなら誰でも可（設計書参照）
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "注文が見つかりません")
    if NEXT_STATUS.get(order.status) != body.status:
        raise HTTPException(
            422,
            f"{order.status} から {body.status} へは遷移できません",
        )
    order.status = body.status
    db.commit()
    return StatusOut(id=order.id, status=order.status)
