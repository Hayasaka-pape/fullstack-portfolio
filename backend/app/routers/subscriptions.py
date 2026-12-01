from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Subscription, User
from app.schemas import (
    SubscriptionIn,
    SubscriptionList,
    SubscriptionOut,
    SubscriptionPatch,
    Summary,
)
from app.security import current_user

router = APIRouter(prefix="/api/subscriptions")


def summarize(db: Session, user_id: int) -> Summary:
    def total(cycle: str):
        return func.coalesce(
            func.sum(case((Subscription.cycle == cycle, Subscription.amount), else_=0)), 0
        )

    monthly, yearly = db.execute(
        select(total("monthly"), total("yearly")).where(Subscription.user_id == user_id)
    ).one()
    monthly, yearly = int(monthly), int(yearly)
    # 月額換算：年額は 12 で割り、合計時に小数第1位で丸める（整数円への四捨五入は表示側）
    equivalent = (Decimal(monthly) + Decimal(yearly) / 12).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    # 年間実額：月額×12回＋年額×1回（月額換算×12 ではない）
    return Summary(monthly_equivalent_total=float(equivalent), annual_total=monthly * 12 + yearly)


def get_owned(db: Session, sub_id: int, user: User) -> Subscription:
    sub = db.get(Subscription, sub_id)
    if sub is None or sub.user_id != user.id:
        raise HTTPException(404, "Subscription not found")
    return sub


@router.get("", response_model=SubscriptionList)
def list_subscriptions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = db.scalars(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.next_renewal_on, Subscription.id)
    ).all()
    return SubscriptionList(
        items=[SubscriptionOut.model_validate(s) for s in items],
        summary=summarize(db, user.id),
    )


@router.post("", response_model=SubscriptionOut, status_code=201)
def create_subscription(
    body: SubscriptionIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    sub = Subscription(user_id=user.id, **body.model_dump())
    db.add(sub)
    db.commit()
    return sub


@router.get("/{sub_id}", response_model=SubscriptionOut)
def get_subscription(sub_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_owned(db, sub_id, user)


@router.patch("/{sub_id}", response_model=SubscriptionOut)
def update_subscription(
    sub_id: int,
    body: SubscriptionPatch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    sub = get_owned(db, sub_id, user)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(sub, key, value)
    db.commit()
    return sub


@router.delete("/{sub_id}", status_code=204)
def delete_subscription(
    sub_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(get_owned(db, sub_id, user))
    db.commit()
