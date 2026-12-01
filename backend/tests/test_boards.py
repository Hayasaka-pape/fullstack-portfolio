def test_create_list_and_get_board(client):
    res = client.post("/api/boards", json={"title": "日本 vs ブラジル", "memo": "W杯 グループE"})
    assert res.status_code == 201
    board = res.json()
    assert board["title"] == "日本 vs ブラジル"
    assert board["memo"] == "W杯 グループE"

    boards = client.get("/api/boards").json()
    assert [b["id"] for b in boards] == [board["id"]]

    detail = client.get(f"/api/boards/{board['id']}").json()
    assert detail["title"] == "日本 vs ブラジル"
    assert detail["comments"] == []


def test_get_missing_board_returns_404(client):
    res = client.get("/api/boards/999")
    assert res.status_code == 404
    assert res.json() == {"detail": "ボードが見つかりません"}


def test_blank_title_returns_422(client):
    res = client.post("/api/boards", json={"title": "   "})
    assert res.status_code == 422
    assert "detail" in res.json()
