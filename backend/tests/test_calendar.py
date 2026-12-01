import pytest


def calendar(client, auth, habit_id, month):
    return client.get(f"/api/habits/{habit_id}/calendar", params={"month": month}, headers=auth)


@pytest.fixture
def boundary_checkins(client, auth, habit_id):
    for day in ("2024-01-31", "2024-02-01", "2024-02-29", "2024-03-01", "2025-12-31", "2026-01-01"):
        client.post(f"/api/habits/{habit_id}/checkins", json={"date": day}, headers=auth)


def test_month_includes_first_and_last_day_only(client, auth, habit_id, boundary_checkins):
    res = calendar(client, auth, habit_id, "2024-02")
    assert res.status_code == 200
    assert res.json() == {"month": "2024-02", "dates": ["2024-02-01", "2024-02-29"], "count": 2}


def test_non_leap_february_ends_on_28th(client, auth, habit_id):
    # うるう年でない 2025 年 2 月：2/28 が月末で、2/29 は存在しない
    for day in ("2025-02-27", "2025-02-28", "2025-03-01"):
        client.post(f"/api/habits/{habit_id}/checkins", json={"date": day}, headers=auth)
    assert calendar(client, auth, habit_id, "2025-02").json() == {
        "month": "2025-02",
        "dates": ["2025-02-27", "2025-02-28"],
        "count": 2,
    }
    assert calendar(client, auth, habit_id, "2025-03").json()["dates"] == ["2025-03-01"]


def test_month_end_31(client, auth, habit_id, boundary_checkins):
    assert calendar(client, auth, habit_id, "2024-01").json()["dates"] == ["2024-01-31"]
    assert calendar(client, auth, habit_id, "2025-12").json()["dates"] == ["2025-12-31"]


def test_month_start_across_year(client, auth, habit_id, boundary_checkins):
    assert calendar(client, auth, habit_id, "2026-01").json()["dates"] == ["2026-01-01"]
    assert calendar(client, auth, habit_id, "2024-03").json()["dates"] == ["2024-03-01"]


def test_empty_month(client, auth, habit_id, boundary_checkins):
    assert calendar(client, auth, habit_id, "2024-04").json() == {"month": "2024-04", "dates": [], "count": 0}


def test_dates_are_sorted(client, auth, habit_id):
    for day in ("2026-11-20", "2026-11-03", "2026-11-11"):
        client.post(f"/api/habits/{habit_id}/checkins", json={"date": day}, headers=auth)
    assert calendar(client, auth, habit_id, "2026-11").json()["dates"] == ["2026-11-03", "2026-11-11", "2026-11-20"]


@pytest.mark.parametrize("month", ["2026-13", "2026-00", "2026-1", "202611", "26-11", "0000-01", "abc"])
def test_invalid_month_is_422(client, auth, habit_id, month):
    res = calendar(client, auth, habit_id, month)
    assert res.status_code == 422
    assert "detail" in res.json()


def test_month_is_required(client, auth, habit_id):
    assert client.get(f"/api/habits/{habit_id}/calendar", headers=auth).status_code == 422
