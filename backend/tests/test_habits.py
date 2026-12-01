def test_create_and_list(client, auth):
    res = client.post("/api/habits", json={"name": "読書", "memo": "1日10ページ"}, headers=auth)
    assert res.status_code == 201
    created = res.json()
    assert created["name"] == "読書"
    assert created["memo"] == "1日10ページ"
    assert created["current_streak"] == 0

    client.post("/api/habits", json={"name": "筋トレ"}, headers=auth)
    habits = client.get("/api/habits", headers=auth).json()
    assert [h["name"] for h in habits] == ["読書", "筋トレ"]
    assert habits[1]["memo"] is None
    assert all("current_streak" in h for h in habits)


def test_create_requires_name(client, auth):
    assert client.post("/api/habits", json={"name": ""}, headers=auth).status_code == 422
    assert client.post("/api/habits", json={}, headers=auth).status_code == 422


def test_get_detail(client, auth, habit_id):
    res = client.get(f"/api/habits/{habit_id}", headers=auth)
    assert res.status_code == 200
    assert res.json()["id"] == habit_id
    assert res.json()["current_streak"] == 0


def test_get_missing_is_404(client, auth):
    assert client.get("/api/habits/999", headers=auth).status_code == 404


def test_patch_partial_update(client, auth, habit_id):
    res = client.patch(f"/api/habits/{habit_id}", json={"memo": "寝る前"}, headers=auth)
    assert res.status_code == 200
    assert res.json()["name"] == "読書"
    assert res.json()["memo"] == "寝る前"

    res = client.patch(f"/api/habits/{habit_id}", json={"name": "読書（技術書）"}, headers=auth)
    assert res.json()["name"] == "読書（技術書）"
    assert res.json()["memo"] == "寝る前"


def test_patch_memo_can_be_cleared(client, auth, habit_id):
    client.patch(f"/api/habits/{habit_id}", json={"memo": "寝る前"}, headers=auth)
    res = client.patch(f"/api/habits/{habit_id}", json={"memo": None}, headers=auth)
    assert res.json()["memo"] is None


def test_patch_name_null_or_empty_is_422(client, auth, habit_id):
    assert client.patch(f"/api/habits/{habit_id}", json={"name": None}, headers=auth).status_code == 422
    assert client.patch(f"/api/habits/{habit_id}", json={"name": ""}, headers=auth).status_code == 422


def test_delete_removes_habit_and_checkins(client, auth, habit_id):
    client.post(f"/api/habits/{habit_id}/checkins", json={"date": "2026-11-01"}, headers=auth)
    assert client.delete(f"/api/habits/{habit_id}", headers=auth).status_code == 204
    assert client.get(f"/api/habits/{habit_id}", headers=auth).status_code == 404
    assert client.get("/api/habits", headers=auth).json() == []
    assert client.delete(f"/api/habits/{habit_id}", headers=auth).status_code == 404

    # SQLite は最大の rowid を再利用しうる。新しい習慣に古いチェックインが紛れ込まないこと
    new_id = client.post("/api/habits", json={"name": "瞑想"}, headers=auth).json()["id"]
    cal = client.get(f"/api/habits/{new_id}/calendar", params={"month": "2026-11"}, headers=auth).json()
    assert cal["dates"] == []
