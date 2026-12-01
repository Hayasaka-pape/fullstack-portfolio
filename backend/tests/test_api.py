from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))


def create_team(client, headers, name="浦和レッズ"):
    res = client.post("/api/teams", json={"name": name}, headers=headers)
    assert res.status_code == 201
    return res.json()


def create_match(client, headers, team_id, kickoff_at, opponent="鹿島アントラーズ"):
    res = client.post(
        "/api/matches",
        json={"team_id": team_id, "opponent": opponent, "kickoff_at": kickoff_at},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def ids(res):
    return [m["id"] for m in res.json()]


# ---- 認証 ----


def test_register_returns_user_without_password(client):
    res = client.post(
        "/api/auth/register",
        json={"email": "Fan@Example.com", "name": "サポーター", "password": "password123"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "fan@example.com"
    assert "password" not in body and "password_hash" not in body


def test_register_duplicate_email_is_409(client):
    payload = {"email": "fan@example.com", "name": "A", "password": "password123"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    payload["email"] = "FAN@example.com"
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 409
    assert "detail" in res.json()


def test_register_validation(client):
    # 不正なメールと短いパスワードは別々に送り、どちらで 422 になるか区別する
    res = client.post(
        "/api/auth/register",
        json={"email": "not-an-email", "name": "A", "password": "password123"},
    )
    assert res.status_code == 422
    res = client.post(
        "/api/auth/register",
        json={"email": "fan@example.com", "name": "A", "password": "short"},
    )
    assert res.status_code == 422


def test_login_and_token_works(client, auth):
    headers = auth()
    assert client.get("/api/teams", headers=headers).status_code == 200


def test_login_wrong_password_is_401(client, auth):
    auth()
    res = client.post(
        "/api/auth/login", json={"email": "fan@example.com", "password": "wrong-password"}
    )
    assert res.status_code == 401
    res = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "password123"}
    )
    assert res.status_code == 401


def test_missing_or_invalid_token_is_401(client):
    assert client.get("/api/teams").status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert client.get("/api/matches", headers=bad).status_code == 401


def test_expired_or_wrong_signature_token_is_401(client, auth):
    import jwt as pyjwt
    from datetime import datetime, timedelta, timezone

    auth()
    expired = pyjwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(hours=1)},
        "test-secret",
        algorithm="HS256",
    )
    assert (
        client.get("/api/teams", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )
    wrong_key = pyjwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "another-secret",
        algorithm="HS256",
    )
    assert (
        client.get("/api/teams", headers={"Authorization": f"Bearer {wrong_key}"}).status_code
        == 401
    )


# ---- チーム ----


def test_team_crud(client, auth):
    h = auth()
    team = client.post(
        "/api/teams", json={"name": "川崎フロンターレ", "memo": "等々力"}, headers=h
    ).json()
    assert team["memo"] == "等々力"
    assert client.get(f"/api/teams/{team['id']}", headers=h).json()["name"] == "川崎フロンターレ"

    res = client.patch(f"/api/teams/{team['id']}", json={"memo": ""}, headers=h)
    assert res.status_code == 200
    assert res.json() == {"id": team["id"], "name": "川崎フロンターレ", "memo": ""}
    assert [t["id"] for t in client.get("/api/teams", headers=h).json()] == [team["id"]]

    assert client.delete(f"/api/teams/{team['id']}", headers=h).status_code == 204
    assert client.get(f"/api/teams/{team['id']}", headers=h).status_code == 404


def test_team_validation(client, auth):
    h = auth()
    assert client.post("/api/teams", json={"name": ""}, headers=h).status_code == 422
    team = create_team(client, h)
    res = client.patch(f"/api/teams/{team['id']}", json={"name": None}, headers=h)
    assert res.status_code == 422


def test_team_with_matches_cannot_be_deleted(client, auth):
    h = auth()
    team = create_team(client, h)
    match = create_match(client, h, team["id"], "2030-05-01T19:00:00+09:00")
    assert client.delete(f"/api/teams/{team['id']}", headers=h).status_code == 409
    client.delete(f"/api/matches/{match['id']}", headers=h)
    assert client.delete(f"/api/teams/{team['id']}", headers=h).status_code == 204


# ---- 試合 ----


def test_match_crud(client, auth):
    h = auth()
    team = create_team(client, h)
    other_team = create_team(client, h, "日本代表")
    res = client.post(
        "/api/matches",
        json={
            "team_id": team["id"],
            "opponent": "横浜F・マリノス",
            "kickoff_at": "2030-03-01T14:00:00+09:00",
            "competition": "J1リーグ",
            "venue": "埼玉スタジアム2002",
        },
        headers=h,
    )
    assert res.status_code == 201
    match = res.json()
    assert match["kickoff_at"] == "2030-03-01T14:00:00+09:00"
    assert match["watch_type"] is None and match["home_score"] is None
    assert client.get(f"/api/matches/{match['id']}", headers=h).json() == match

    res = client.patch(
        f"/api/matches/{match['id']}",
        json={"team_id": other_team["id"], "venue": "DAZN", "kickoff_at": "2030-03-01T15:00:00+09:00"},
        headers=h,
    )
    assert res.status_code == 200
    updated = res.json()
    assert updated["team_id"] == other_team["id"]
    assert updated["venue"] == "DAZN"
    assert updated["kickoff_at"] == "2030-03-01T15:00:00+09:00"
    assert updated["competition"] == "J1リーグ"  # 省略した項目は変わらない

    assert client.delete(f"/api/matches/{match['id']}", headers=h).status_code == 204
    assert client.get(f"/api/matches/{match['id']}", headers=h).status_code == 404


def test_match_validation(client, auth):
    h = auth()
    team = create_team(client, h)
    base = {"team_id": team["id"], "opponent": "G大阪", "kickoff_at": "2030-01-01T19:00:00+09:00"}
    assert client.post("/api/matches", json={**base, "watch_type": "テレビ"}, headers=h).status_code == 422
    assert client.post("/api/matches", json={**base, "home_score": -1}, headers=h).status_code == 422
    assert client.post("/api/matches", json={**base, "home_score": 100}, headers=h).status_code == 422
    assert client.post("/api/matches", json={**base, "away_score": 100}, headers=h).status_code == 422
    assert client.post("/api/matches", json={**base, "kickoff_at": "明日"}, headers=h).status_code == 422
    match = create_match(client, h, team["id"], base["kickoff_at"])
    for field in ("opponent", "kickoff_at", "team_id"):
        res = client.patch(f"/api/matches/{match['id']}", json={field: None}, headers=h)
        assert res.status_code == 422, field


def test_kickoff_without_offset_is_jst(client, auth):
    h = auth()
    team = create_team(client, h)
    match = create_match(client, h, team["id"], "2030-01-01T19:00:00")
    assert match["kickoff_at"] == "2030-01-01T19:00:00+09:00"


def test_patch_kickoff_without_offset_is_jst(client, auth):
    h = auth()
    team = create_team(client, h)
    match = create_match(client, h, team["id"], "2030-01-01T19:00:00+09:00")
    res = client.patch(
        f"/api/matches/{match['id']}", json={"kickoff_at": "2030-02-01T20:30:00"}, headers=h
    )
    assert res.status_code == 200
    assert res.json()["kickoff_at"] == "2030-02-01T20:30:00+09:00"


def test_kickoff_with_other_offset_is_returned_in_jst(client, auth):
    h = auth()
    team = create_team(client, h)
    # 欧州の試合をロンドン時間（UTC+0）で入力しても、同じ瞬間の JST で返る
    match = create_match(client, h, team["id"], "2030-01-01T20:00:00Z")
    assert match["kickoff_at"] == "2030-01-02T05:00:00+09:00"


def test_upcoming_past_boundary_around_now(client, auth):
    h = auth()
    team = create_team(client, h)
    now = datetime.now(JST)
    just_past = create_match(client, h, team["id"], (now - timedelta(minutes=1)).isoformat())
    just_next = create_match(client, h, team["id"], (now + timedelta(minutes=1)).isoformat())
    # 同じ瞬間を UTC 表記で入力しても絶対時刻で判定される
    utc_past = create_match(
        client, h, team["id"], (now - timedelta(seconds=30)).astimezone(timezone.utc).isoformat()
    )
    utc_next = create_match(
        client, h, team["id"], (now + timedelta(seconds=30)).astimezone(timezone.utc).isoformat()
    )

    upcoming = client.get("/api/matches?when=upcoming", headers=h)
    past = client.get("/api/matches?when=past", headers=h)
    assert ids(upcoming) == [utc_next["id"], just_next["id"]]
    assert ids(past) == [utc_past["id"], just_past["id"]]


def test_list_ordering_uses_absolute_time(client, auth):
    h = auth()
    team = create_team(client, h)
    # 表記上は 20:00 の方が遅いが、絶対時刻では 12:00Z（= 21:00 JST）の方が遅い
    late = create_match(client, h, team["id"], "2030-06-01T12:00:00Z")
    early = create_match(client, h, team["id"], "2030-06-01T20:00:00+09:00")
    old_late = create_match(client, h, team["id"], "2020-06-01T12:00:00Z")
    old_early = create_match(client, h, team["id"], "2020-06-01T20:00:00+09:00")

    assert ids(client.get("/api/matches?when=upcoming", headers=h)) == [early["id"], late["id"]]
    assert ids(client.get("/api/matches?when=past", headers=h)) == [old_late["id"], old_early["id"]]
    assert ids(client.get("/api/matches", headers=h)) == [
        old_early["id"], old_late["id"], early["id"], late["id"],
    ]
    assert client.get("/api/matches?when=someday", headers=h).status_code == 422


def test_filter_by_team(client, auth):
    h = auth()
    reds = create_team(client, h)
    japan = create_team(client, h, "日本代表")
    m1 = create_match(client, h, reds["id"], "2030-01-01T19:00:00+09:00")
    create_match(client, h, japan["id"], "2030-01-02T19:00:00+09:00")
    res = client.get(f"/api/matches?when=upcoming&team_id={reds['id']}", headers=h)
    assert ids(res) == [m1["id"]]


# ---- 観戦記録 ----


def test_watch_record_patch(client, auth):
    h = auth()
    team = create_team(client, h)
    match = create_match(client, h, team["id"], "2020-04-01T19:00:00+09:00")
    res = client.patch(
        f"/api/matches/{match['id']}",
        json={"home_score": 2, "away_score": 1, "watch_type": "現地", "memo": "逆転勝ち"},
        headers=h,
    )
    assert res.status_code == 200
    rec = res.json()
    assert (rec["home_score"], rec["away_score"], rec["watch_type"], rec["memo"]) == (
        2, 1, "現地", "逆転勝ち",
    )
    past = client.get("/api/matches?when=past", headers=h).json()
    assert past[0]["memo"] == "逆転勝ち"

    # null で記録を取り消せる
    res = client.patch(
        f"/api/matches/{match['id']}",
        json={"home_score": None, "away_score": None, "watch_type": None},
        headers=h,
    )
    cleared = res.json()
    assert cleared["home_score"] is None and cleared["watch_type"] is None
    assert cleared["memo"] == "逆転勝ち"


# ---- 他人のデータ ----


def test_other_users_team_is_404(client, auth):
    alice = auth("alice@example.com")
    bob = auth("bob@example.com")
    team = create_team(client, alice)
    url = f"/api/teams/{team['id']}"
    assert client.get(url, headers=bob).status_code == 404
    assert client.patch(url, json={"name": "乗っ取り"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert client.get("/api/teams", headers=bob).json() == []
    assert client.get(url, headers=alice).json()["name"] == "浦和レッズ"


def test_other_users_match_is_404(client, auth):
    alice = auth("alice@example.com")
    bob = auth("bob@example.com")
    team = create_team(client, alice)
    match = create_match(client, alice, team["id"], "2030-01-01T19:00:00+09:00")
    url = f"/api/matches/{match['id']}"
    assert client.get(url, headers=bob).status_code == 404
    assert client.patch(url, json={"memo": "x"}, headers=bob).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert client.get("/api/matches", headers=bob).json() == []
    assert client.get(f"/api/matches?team_id={team['id']}", headers=bob).status_code == 404
    assert client.get(url, headers=alice).json()["memo"] == ""


def test_cannot_use_other_users_team_for_match(client, auth):
    alice = auth("alice@example.com")
    bob = auth("bob@example.com")
    alice_team = create_team(client, alice)
    bob_team = create_team(client, bob, "FC東京")
    res = client.post(
        "/api/matches",
        json={"team_id": alice_team["id"], "opponent": "x", "kickoff_at": "2030-01-01T19:00:00+09:00"},
        headers=bob,
    )
    assert res.status_code == 404
    match = create_match(client, bob, bob_team["id"], "2030-01-01T19:00:00+09:00")
    res = client.patch(f"/api/matches/{match['id']}", json={"team_id": alice_team["id"]}, headers=bob)
    assert res.status_code == 404
