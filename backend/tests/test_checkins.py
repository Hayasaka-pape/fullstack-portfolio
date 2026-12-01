import datetime as dt

from app.main import calc_streak

TODAY = dt.date.today()


def days_ago(n: int) -> str:
    return (TODAY - dt.timedelta(days=n)).isoformat()


def checkin(client, auth, habit_id, day: str | None = None):
    body = {"date": day} if day else None
    return client.post(f"/api/habits/{habit_id}/checkins", json=body, headers=auth)


def streak(client, auth, habit_id) -> int:
    return client.get(f"/api/habits/{habit_id}", headers=auth).json()["current_streak"]


def month_dates(client, auth, habit_id, month: str) -> list[str]:
    res = client.get(f"/api/habits/{habit_id}/calendar", params={"month": month}, headers=auth)
    return res.json()["dates"]


# ---------- 冪等性・取消 ----------

def test_checkin_defaults_to_today(client, auth, habit_id):
    res = checkin(client, auth, habit_id)
    assert res.status_code == 200
    assert res.json() == {"habit_id": habit_id, "date": TODAY.isoformat()}


def test_checkin_twice_same_day_is_one_row(client, auth, habit_id):
    first = checkin(client, auth, habit_id, "2026-11-10")
    second = checkin(client, auth, habit_id, "2026-11-10")
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    cal = client.get(f"/api/habits/{habit_id}/calendar", params={"month": "2026-11"}, headers=auth).json()
    assert cal["dates"] == ["2026-11-10"]
    assert cal["count"] == 1


def test_checkin_today_twice_without_body_is_one_row(client, auth, habit_id):
    checkin(client, auth, habit_id)
    checkin(client, auth, habit_id)
    assert month_dates(client, auth, habit_id, TODAY.strftime("%Y-%m")) == [TODAY.isoformat()]
    assert streak(client, auth, habit_id) == 1


def test_checkin_invalid_date_is_422(client, auth, habit_id):
    assert checkin(client, auth, habit_id, "2026-02-30").status_code == 422


def test_delete_checkin_invalid_date_is_422(client, auth, habit_id):
    assert client.delete(f"/api/habits/{habit_id}/checkins/2026-02-30", headers=auth).status_code == 422


def test_checkin_missing_habit_is_404(client, auth):
    assert checkin(client, auth, 999).status_code == 404


def test_delete_checkin(client, auth, habit_id):
    checkin(client, auth, habit_id, "2026-11-10")
    checkin(client, auth, habit_id, "2026-11-11")
    res = client.delete(f"/api/habits/{habit_id}/checkins/2026-11-10", headers=auth)
    assert res.status_code == 204
    assert month_dates(client, auth, habit_id, "2026-11") == ["2026-11-11"]


def test_delete_checkin_is_idempotent(client, auth, habit_id):
    assert client.delete(f"/api/habits/{habit_id}/checkins/2026-11-10", headers=auth).status_code == 204
    assert client.delete(f"/api/habits/{habit_id}/checkins/2026-11-10", headers=auth).status_code == 204


def test_toggle_today_updates_streak(client, auth, habit_id):
    checkin(client, auth, habit_id, days_ago(1))
    checkin(client, auth, habit_id)
    assert streak(client, auth, habit_id) == 2
    client.delete(f"/api/habits/{habit_id}/checkins/{TODAY.isoformat()}", headers=auth)
    assert streak(client, auth, habit_id) == 1  # 昨日までの連続は残る


# ---------- streak（API経由・今日基準） ----------

def test_streak_consecutive_including_today(client, auth, habit_id):
    for n in range(5):
        checkin(client, auth, habit_id, days_ago(n))
    assert streak(client, auth, habit_id) == 5


def test_streak_until_yesterday_counts_when_today_unchecked(client, auth, habit_id):
    for n in (1, 2, 3):
        checkin(client, auth, habit_id, days_ago(n))
    assert streak(client, auth, habit_id) == 3


def test_streak_broken_by_gap(client, auth, habit_id):
    for n in (0, 1, 3, 4, 5):  # 2日前が抜けている
        checkin(client, auth, habit_id, days_ago(n))
    assert streak(client, auth, habit_id) == 2


def test_streak_zero_when_last_checkin_two_days_ago(client, auth, habit_id):
    for n in (2, 3, 4):
        checkin(client, auth, habit_id, days_ago(n))
    assert streak(client, auth, habit_id) == 0


def test_streak_in_list_is_per_habit(client, auth, habit_id):
    other = client.post("/api/habits", json={"name": "筋トレ"}, headers=auth).json()["id"]
    for n in (0, 1, 2):
        checkin(client, auth, habit_id, days_ago(n))
    checkin(client, auth, other, days_ago(1))
    habits = {h["id"]: h["current_streak"] for h in client.get("/api/habits", headers=auth).json()}
    assert habits == {habit_id: 3, other: 1}


def test_future_checkin_does_not_extend_streak(client, auth, habit_id):
    checkin(client, auth, habit_id, (TODAY + dt.timedelta(days=1)).isoformat())
    assert streak(client, auth, habit_id) == 0


# ---------- streak（純関数・日付固定で月またぎ／年またぎ） ----------

def test_calc_streak_across_month_boundary():
    dates = {dt.date(2026, 2, 27), dt.date(2026, 2, 28), dt.date(2026, 3, 1), dt.date(2026, 3, 2)}
    assert calc_streak(dates, dt.date(2026, 3, 2)) == 4


def test_calc_streak_across_non_leap_february():
    # うるう年でない 2025 年：2/28 → 3/1 をまたいで連続する
    dates = {dt.date(2025, 2, 27), dt.date(2025, 2, 28), dt.date(2025, 3, 1)}
    assert calc_streak(dates, dt.date(2025, 3, 1)) == 3


def test_calc_streak_across_year_boundary_until_yesterday():
    dates = {dt.date(2025, 12, 30), dt.date(2025, 12, 31)}
    assert calc_streak(dates, dt.date(2026, 1, 1)) == 2


def test_calc_streak_empty():
    assert calc_streak(set(), dt.date(2026, 11, 30)) == 0
