import pytest


def make_league(client, h, names):
    """リーグとチームを作り、(league_id, {チーム名: team_id}) を返す"""
    league_id = client.post("/api/leagues", json={"name": "L"}, headers=h).json()["id"]
    ids = {n: client.post(f"/api/leagues/{league_id}/teams", json={"name": n}, headers=h).json()["id"] for n in names}
    return league_id, ids


def play(client, h, league_id, home, away, hs, as_, day="2026-04-01"):
    res = client.post(
        f"/api/leagues/{league_id}/matches",
        json={"home_team_id": home, "away_team_id": away, "home_score": hs, "away_score": as_, "played_on": day},
        headers=h,
    )
    assert res.status_code == 201, res.text
    return res.json()


def table(client, h, league_id):
    res = client.get(f"/api/leagues/{league_id}/table", headers=h)
    assert res.status_code == 200
    return res.json()


# ---------- 認証 ----------

def test_register_and_login(client):
    res = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "password123"})
    assert res.status_code == 201
    assert "password_hash" not in res.json()
    res = client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert res.status_code == 200
    assert res.json()["access_token"]


def test_register_duplicate_email(client):
    body = {"email": "a@example.com", "name": "A", "password": "password123"}
    client.post("/api/auth/register", json=body)
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_login_wrong_password(client):
    client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "password123"})
    res = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-password"})
    assert res.status_code == 401
    assert "detail" in res.json()


def test_login_unknown_user(client):
    res = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert res.status_code == 401


def test_requires_token(client):
    assert client.get("/api/leagues").status_code == 401
    assert client.get("/api/leagues", headers={"Authorization": "Bearer broken"}).status_code == 401


# ---------- CRUD ----------

def test_league_crud(client, login):
    h = login("a@example.com")
    res = client.post("/api/leagues", json={"name": "J1"}, headers=h)
    assert res.status_code == 201
    league_id = res.json()["id"]
    assert client.get("/api/leagues", headers=h).json() == [{"id": league_id, "name": "J1"}]
    assert client.delete(f"/api/leagues/{league_id}", headers=h).status_code == 204
    assert client.get("/api/leagues", headers=h).json() == []


def test_league_delete_cascades(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    m = play(client, h, league_id, t["A"], t["B"], 1, 0)
    client.delete(f"/api/leagues/{league_id}", headers=h)
    assert client.get(f"/api/teams/{t['A']}", headers=h).status_code == 404
    assert client.delete(f"/api/matches/{m['id']}", headers=h).status_code == 404


def test_team_crud(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Alpha"])
    res = client.patch(f"/api/teams/{t['Alpha']}", json={"name": "Alpha FC"}, headers=h)
    assert res.status_code == 200 and res.json()["name"] == "Alpha FC"
    assert [x["name"] for x in client.get(f"/api/leagues/{league_id}/teams", headers=h).json()] == ["Alpha FC"]
    assert client.delete(f"/api/teams/{t['Alpha']}", headers=h).status_code == 204
    assert client.get(f"/api/leagues/{league_id}/teams", headers=h).json() == []


def test_team_name_unique_in_league(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Alpha", "Bravo"])
    assert client.post(f"/api/leagues/{league_id}/teams", json={"name": "Alpha"}, headers=h).status_code == 409
    assert client.patch(f"/api/teams/{t['Bravo']}", json={"name": "Alpha"}, headers=h).status_code == 409
    other_league, _ = make_league(client, h, ["Alpha"])  # 別リーグなら同名可
    assert other_league != league_id


def test_match_crud(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B", "C"])
    m = play(client, h, league_id, t["A"], t["B"], 2, 1)
    assert client.get(f"/api/leagues/{league_id}/matches", headers=h).json() == [m]

    res = client.patch(f"/api/matches/{m['id']}", json={"away_team_id": t["C"], "away_score": 3}, headers=h)
    assert res.status_code == 200
    assert res.json()["away_team_id"] == t["C"] and res.json()["away_score"] == 3 and res.json()["home_score"] == 2

    # 明示的な null は黙って無視せず 422
    assert client.patch(f"/api/matches/{m['id']}", json={"home_score": None}, headers=h).status_code == 422

    assert client.delete(f"/api/matches/{m['id']}", headers=h).status_code == 204
    assert client.get(f"/api/leagues/{league_id}/matches", headers=h).json() == []


def test_team_delete_removes_its_matches(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    play(client, h, league_id, t["A"], t["B"], 1, 0)
    client.delete(f"/api/teams/{t['B']}", headers=h)
    assert client.get(f"/api/leagues/{league_id}/matches", headers=h).json() == []
    assert table(client, h, league_id)[0]["played"] == 0


def test_team_detail_lists_matches(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B", "C"])
    m1 = play(client, h, league_id, t["A"], t["B"], 1, 0, "2026-04-01")
    m2 = play(client, h, league_id, t["C"], t["A"], 2, 2, "2026-04-08")
    play(client, h, league_id, t["B"], t["C"], 0, 0, "2026-04-15")
    res = client.get(f"/api/teams/{t['A']}", headers=h)
    assert res.status_code == 200
    assert res.json() == {"id": t["A"], "league_id": league_id, "name": "A", "matches": [m1, m2]}


# ---------- 試合のバリデーション ----------

def test_same_team_match_is_422(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    body = {"home_team_id": t["A"], "away_team_id": t["A"], "home_score": 1, "away_score": 0, "played_on": "2026-04-01"}
    res = client.post(f"/api/leagues/{league_id}/matches", json=body, headers=h)
    assert res.status_code == 422
    assert res.json()["detail"] == "home and away team must differ"
    m = play(client, h, league_id, t["A"], t["B"], 1, 0)
    res = client.patch(f"/api/matches/{m['id']}", json={"away_team_id": t["A"]}, headers=h)
    assert res.status_code == 422
    assert res.json()["detail"] == "home and away team must differ"


def test_score_100_is_422(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    body = {"home_team_id": t["A"], "away_team_id": t["B"], "home_score": 100, "away_score": 0, "played_on": "2026-04-01"}
    assert client.post(f"/api/leagues/{league_id}/matches", json=body, headers=h).status_code == 422
    m = play(client, h, league_id, t["A"], t["B"], 99, 0)
    assert client.patch(f"/api/matches/{m['id']}", json={"away_score": 100}, headers=h).status_code == 422


def test_match_requires_score_and_date(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    body = {"home_team_id": t["A"], "away_team_id": t["B"], "played_on": "2026-04-01"}
    assert client.post(f"/api/leagues/{league_id}/matches", json=body, headers=h).status_code == 422
    body = {"home_team_id": t["A"], "away_team_id": t["B"], "home_score": -1, "away_score": 0, "played_on": "2026-04-01"}
    assert client.post(f"/api/leagues/{league_id}/matches", json=body, headers=h).status_code == 422


def test_match_team_from_other_league_is_422(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    _, other = make_league(client, h, ["X"])
    body = {"home_team_id": t["A"], "away_team_id": other["X"], "home_score": 1, "away_score": 0, "played_on": "2026-04-01"}
    assert client.post(f"/api/leagues/{league_id}/matches", json=body, headers=h).status_code == 422
    m = play(client, h, league_id, t["A"], t["B"], 1, 0)
    assert client.patch(f"/api/matches/{m['id']}", json={"home_team_id": other["X"]}, headers=h).status_code == 422
    assert client.patch(f"/api/matches/{m['id']}", json={"home_team_id": 999999}, headers=h).status_code == 422


# ---------- 順位表 ----------

def test_table_values(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    play(client, h, league_id, t["A"], t["B"], 3, 1)
    play(client, h, league_id, t["B"], t["A"], 2, 2)
    assert table(client, h, league_id) == [
        {"position": 1, "team_id": t["A"], "team_name": "A", "played": 2, "won": 1, "drawn": 1, "lost": 0,
         "goals_for": 5, "goals_against": 3, "goal_diff": 2, "points": 4},
        {"position": 2, "team_id": t["B"], "team_name": "B", "played": 2, "won": 0, "drawn": 1, "lost": 1,
         "goals_for": 3, "goals_against": 5, "goal_diff": -2, "points": 1},
    ]


def test_tiebreak_points_first(client, login):
    # Zulu：勝点6・得失点差+2 ／ Alpha：勝点3・得失点差+5 → 勝点が優先され Zulu が上
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Alpha", "Bravo", "Zulu"])
    play(client, h, league_id, t["Zulu"], t["Bravo"], 1, 0)
    play(client, h, league_id, t["Zulu"], t["Bravo"], 1, 0)
    play(client, h, league_id, t["Alpha"], t["Bravo"], 5, 0)
    rows = table(client, h, league_id)
    assert [r["team_name"] for r in rows] == ["Zulu", "Alpha", "Bravo"]
    assert [(r["points"], r["goal_diff"]) for r in rows[:2]] == [(6, 2), (3, 5)]


def test_tiebreak_goal_diff(client, login):
    # 勝点同じ(3)。Zulu：得失点差+2・総得点2 ／ Alpha：得失点差+1・総得点4 → 得失点差が総得点より優先
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Alpha", "Xray", "Yankee", "Zulu"])
    play(client, h, league_id, t["Zulu"], t["Xray"], 2, 0)
    play(client, h, league_id, t["Alpha"], t["Yankee"], 4, 3)
    rows = table(client, h, league_id)
    assert [r["team_name"] for r in rows[:2]] == ["Zulu", "Alpha"]
    assert [(r["points"], r["goal_diff"], r["goals_for"]) for r in rows[:2]] == [(3, 2, 2), (3, 1, 4)]


def test_tiebreak_goals_for(client, login):
    # 全チーム勝点1・得失点差0。Yankee/Zulu は総得点2、Alpha/Bravo は0 → 総得点がチーム名より優先
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Alpha", "Bravo", "Yankee", "Zulu"])
    play(client, h, league_id, t["Zulu"], t["Yankee"], 2, 2)
    play(client, h, league_id, t["Alpha"], t["Bravo"], 0, 0)
    rows = table(client, h, league_id)
    assert [r["team_name"] for r in rows] == ["Yankee", "Zulu", "Alpha", "Bravo"]
    assert {(r["points"], r["goal_diff"]) for r in rows} == {(1, 0)}


def test_tiebreak_team_name(client, login):
    # 勝点・得失点差・総得点がすべて同じ → チーム名の昇順
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["Delta", "Charlie", "Bravo", "Alpha"])
    play(client, h, league_id, t["Delta"], t["Alpha"], 1, 1)
    play(client, h, league_id, t["Charlie"], t["Bravo"], 1, 1)
    rows = table(client, h, league_id)
    assert [r["team_name"] for r in rows] == ["Alpha", "Bravo", "Charlie", "Delta"]
    assert [r["position"] for r in rows] == [1, 2, 3, 4]


def test_team_without_matches_shows_zeros(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B", "Idle"])
    play(client, h, league_id, t["A"], t["B"], 0, 1)
    rows = table(client, h, league_id)
    idle = next(r for r in rows if r["team_name"] == "Idle")
    assert idle == {"position": 2, "team_id": t["Idle"], "team_name": "Idle", "played": 0, "won": 0, "drawn": 0,
                    "lost": 0, "goals_for": 0, "goals_against": 0, "goal_diff": 0, "points": 0}
    assert [r["team_name"] for r in rows] == ["B", "Idle", "A"]  # 得失点差 0 の Idle が -1 の A より上


def test_table_reflects_patched_match(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    m = play(client, h, league_id, t["A"], t["B"], 2, 0)
    assert [(r["team_name"], r["points"]) for r in table(client, h, league_id)] == [("A", 3), ("B", 0)]
    assert client.patch(f"/api/matches/{m['id']}", json={"home_score": 0, "away_score": 1}, headers=h).status_code == 200
    rows = table(client, h, league_id)
    assert [(r["team_name"], r["points"], r["goal_diff"]) for r in rows] == [("B", 3, 1), ("A", 0, -1)]


def test_empty_league_table(client, login):
    h = login("a@example.com")
    league_id, _ = make_league(client, h, [])
    assert table(client, h, league_id) == []


def test_table_ignores_other_leagues(client, login):
    h = login("a@example.com")
    league_id, t = make_league(client, h, ["A", "B"])
    other_id, o = make_league(client, h, ["X", "Y"])
    play(client, h, other_id, o["X"], o["Y"], 5, 0)
    assert {r["played"] for r in table(client, h, league_id)} == {0}


# ---------- 他人のデータは 404 で隠す ----------

@pytest.mark.parametrize("method,path,body", [
    ("get", "/api/leagues/{league}/teams", None),
    ("post", "/api/leagues/{league}/teams", {"name": "Hack"}),
    ("get", "/api/leagues/{league}/matches", None),
    ("post", "/api/leagues/{league}/matches",
     {"home_team_id": 1, "away_team_id": 2, "home_score": 1, "away_score": 0, "played_on": "2026-04-01"}),
    ("get", "/api/leagues/{league}/table", None),
    ("delete", "/api/leagues/{league}", None),
    ("get", "/api/teams/{team}", None),
    ("patch", "/api/teams/{team}", {"name": "Hack"}),
    ("delete", "/api/teams/{team}", None),
    ("patch", "/api/matches/{match}", {"home_score": 9}),
    ("delete", "/api/matches/{match}", None),
])
def test_other_users_data_is_404(client, login, method, path, body):
    owner = login("owner@example.com")
    league_id, t = make_league(client, owner, ["A", "B"])
    m = play(client, owner, league_id, t["A"], t["B"], 1, 0)
    intruder = login("intruder@example.com")

    url = path.format(league=league_id, team=t["A"], match=m["id"])
    kwargs = {"headers": intruder} if body is None else {"headers": intruder, "json": body}
    assert getattr(client, method)(url, **kwargs).status_code == 404
    assert client.get("/api/leagues", headers=intruder).json() == []

    # 所有者側のデータは無傷
    assert client.get(f"/api/leagues/{league_id}/matches", headers=owner).json() == [m]
    assert [r["team_name"] for r in table(client, owner, league_id)] == ["A", "B"]
