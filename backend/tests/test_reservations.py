import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import func, select

from app.db import Reservation, SessionLocal

DAY = date.today() + timedelta(days=2)


def at(hour: int, minute: int = 0, day: date = DAY) -> str:
    return datetime.combine(day, time(hour, minute)).isoformat()


def book(client, headers, resource_id, start, end):
    return client.post(
        "/api/reservations", json={"resource_id": resource_id, "start_at": start, "end_at": end}, headers=headers
    )


# ---------- 作成とバリデーション ----------
def test_create_reservation(client, alice, resource_id):
    r = book(client, alice, resource_id, at(10), at(11))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "active"
    assert body["resource_id"] == resource_id
    assert datetime.fromisoformat(body["start_at"]) == datetime.fromisoformat(at(10))


@pytest.mark.parametrize("start,end", [(at(11), at(10)), (at(10), at(10))], ids=["reversed", "zero-length"])
def test_end_must_be_after_start(client, alice, resource_id, start, end):
    assert book(client, alice, resource_id, start, end).status_code == 422


def test_past_reservation_is_422(client, alice, resource_id):
    yesterday = date.today() - timedelta(days=1)
    assert book(client, alice, resource_id, at(10, day=yesterday), at(11, day=yesterday)).status_code == 422


def test_unknown_resource_is_404(client, alice):
    assert book(client, alice, 999, at(10), at(11)).status_code == 404


# ---------- 重なり判定（境界ケース） ----------
@pytest.mark.parametrize(
    "start,end",
    [
        (at(10), at(11)),  # 完全一致
        (at(9, 30), at(10, 30)),  # 前側が重なる
        (at(10, 30), at(11, 30)),  # 後側が重なる
        (at(10, 15), at(10, 45)),  # 内側に含まれる
        (at(9), at(12)),  # 外側から包む
        (at(10, 59), at(11, 30)),  # 1分だけ重なる
    ],
    ids=["same", "overlap-start", "overlap-end", "inside", "covering", "one-minute"],
)
def test_overlap_is_409(client, alice, bob, resource_id, start, end):
    assert book(client, alice, resource_id, at(10), at(11)).status_code == 201
    r = book(client, bob, resource_id, start, end)
    assert r.status_code == 409
    assert "detail" in r.json()


@pytest.mark.parametrize(
    "start,end",
    [(at(9), at(10)), (at(11), at(12))],
    ids=["ends-when-existing-starts", "starts-when-existing-ends"],
)
def test_touching_boundaries_do_not_overlap(client, alice, resource_id, start, end):
    assert book(client, alice, resource_id, at(10), at(11)).status_code == 201
    assert book(client, alice, resource_id, start, end).status_code == 201


def test_same_time_on_other_resource_is_ok(client, alice, resource_id):
    other = client.post("/api/resources", json={"name": "会議室B"}, headers=alice).json()["id"]
    assert book(client, alice, resource_id, at(10), at(11)).status_code == 201
    assert book(client, alice, other, at(10), at(11)).status_code == 201


# ---------- キャンセル ----------
def test_rebook_after_cancel(client, alice, bob, resource_id):
    rid = book(client, alice, resource_id, at(10), at(11)).json()["id"]
    assert book(client, bob, resource_id, at(10), at(11)).status_code == 409

    assert client.delete(f"/api/reservations/{rid}", headers=alice).status_code == 204
    mine = client.get("/api/reservations/mine", headers=alice).json()
    assert mine[0]["status"] == "cancelled"  # 物理削除ではなく status 変更

    assert book(client, bob, resource_id, at(10), at(11)).status_code == 201


# ---------- 他人の予約 ----------
def test_mine_lists_only_own_reservations(client, alice, bob, resource_id):
    book(client, alice, resource_id, at(10), at(11))
    book(client, bob, resource_id, at(13), at(14))
    mine = client.get("/api/reservations/mine", headers=alice).json()
    assert len(mine) == 1
    assert datetime.fromisoformat(mine[0]["start_at"]) == datetime.fromisoformat(at(10))


def test_cannot_cancel_others_reservation(client, alice, bob, resource_id):
    rid = book(client, alice, resource_id, at(10), at(11)).json()["id"]
    assert client.delete(f"/api/reservations/{rid}", headers=bob).status_code == 404
    assert client.get("/api/reservations/mine", headers=alice).json()[0]["status"] == "active"


def test_cancel_unknown_reservation_is_404(client, alice):
    assert client.delete("/api/reservations/999", headers=alice).status_code == 404


# ---------- 日付指定の予約済み時間帯 ----------
def test_day_reservations_lists_active_slots_of_that_day(client, alice, bob, resource_id):
    book(client, alice, resource_id, at(13), at(14))
    book(client, bob, resource_id, at(10), at(11))
    cancelled = book(client, alice, resource_id, at(15), at(16)).json()["id"]
    client.delete(f"/api/reservations/{cancelled}", headers=alice)
    next_day = DAY + timedelta(days=1)
    book(client, alice, resource_id, at(10, day=next_day), at(11, day=next_day))

    r = client.get(f"/api/resources/{resource_id}/reservations?date={DAY.isoformat()}", headers=alice)
    assert r.status_code == 200
    slots = r.json()
    # キャンセル済み・別日は含まず、開始順。誰の予約かは返さない
    assert [datetime.fromisoformat(s["start_at"]).hour for s in slots] == [10, 13]
    assert all(set(s) == {"start_at", "end_at"} for s in slots)


def test_day_reservations_include_slot_crossing_midnight(client, alice, resource_id):
    next_day = DAY + timedelta(days=1)
    assert book(client, alice, resource_id, at(23), at(1, day=next_day)).status_code == 201
    for d in (DAY, next_day):
        slots = client.get(f"/api/resources/{resource_id}/reservations?date={d.isoformat()}", headers=alice).json()
        assert len(slots) == 1


# ---------- 同時リクエスト（この作品の核） ----------
def test_concurrent_overlapping_requests_only_one_succeeds(client, alice, resource_id):
    n = 10
    barrier = threading.Barrier(n, timeout=10)

    def attempt(i: int) -> int:
        barrier.wait()  # 全スレッドを揃えてから一斉に投げる
        # 開始を1分ずつずらしているが、どの2件も互いに重なる
        return book(client, alice, resource_id, at(10, i), at(11, i)).status_code

    with ThreadPoolExecutor(max_workers=n) as pool:
        codes = list(pool.map(attempt, range(n)))

    assert codes.count(201) == 1, codes
    assert codes.count(409) == n - 1, codes
    with SessionLocal() as db:
        active = db.scalar(
            select(func.count()).select_from(Reservation).where(Reservation.status == "active")
        )
    assert active == 1
