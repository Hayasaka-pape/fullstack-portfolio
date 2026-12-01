"""他人の習慣は存在しないものとして 404 で隠す。"""


def test_other_users_habit_not_in_list(client, auth, other_auth, habit_id):
    assert client.get("/api/habits", headers=other_auth).json() == []


def test_other_users_habit_is_404_for_every_endpoint(client, auth, other_auth, habit_id):
    base = f"/api/habits/{habit_id}"
    assert client.get(base, headers=other_auth).status_code == 404
    assert client.patch(base, json={"name": "乗っ取り"}, headers=other_auth).status_code == 404
    assert client.delete(base, headers=other_auth).status_code == 404
    assert client.post(f"{base}/checkins", json={"date": "2026-11-01"}, headers=other_auth).status_code == 404
    assert client.delete(f"{base}/checkins/2026-11-01", headers=other_auth).status_code == 404
    assert client.get(f"{base}/calendar", params={"month": "2026-11"}, headers=other_auth).status_code == 404


def test_other_user_cannot_change_owner_data(client, auth, other_auth, habit_id):
    base = f"/api/habits/{habit_id}"
    client.post(f"{base}/checkins", json={"date": "2026-11-01"}, headers=auth)

    client.patch(base, json={"name": "乗っ取り"}, headers=other_auth)
    client.post(f"{base}/checkins", json={"date": "2026-11-02"}, headers=other_auth)
    client.delete(f"{base}/checkins/2026-11-01", headers=other_auth)
    client.delete(base, headers=other_auth)

    assert client.get(base, headers=auth).json()["name"] == "読書"
    cal = client.get(f"{base}/calendar", params={"month": "2026-11"}, headers=auth).json()
    assert cal["dates"] == ["2026-11-01"]


def test_missing_and_foreign_habit_are_indistinguishable(client, auth, other_auth, habit_id):
    foreign = client.get(f"/api/habits/{habit_id}", headers=other_auth)
    missing = client.get("/api/habits/999", headers=other_auth)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
