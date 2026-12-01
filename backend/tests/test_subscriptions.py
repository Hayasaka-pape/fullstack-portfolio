import pytest


def payload(**overrides):
    data = {
        "name": "Netflix",
        "amount": 1490,
        "cycle": "monthly",
        "next_renewal_on": "2026-12-15",
        "memo": "家族で共有",
    }
    return {**data, **overrides}


def create(client, headers, **overrides):
    res = client.post("/api/subscriptions", json=payload(**overrides), headers=headers)
    assert res.status_code == 201
    return res.json()


def test_crud(client, headers):
    sub = create(client, headers)
    assert sub["name"] == "Netflix"
    assert sub["memo"] == "家族で共有"

    res = client.get(f"/api/subscriptions/{sub['id']}", headers=headers)
    assert res.status_code == 200
    assert res.json() == sub

    res = client.patch(
        f"/api/subscriptions/{sub['id']}", json={"amount": 1590, "memo": None}, headers=headers
    )
    assert res.status_code == 200
    assert res.json()["amount"] == 1590
    assert res.json()["memo"] is None
    assert res.json()["name"] == "Netflix"

    res = client.delete(f"/api/subscriptions/{sub['id']}", headers=headers)
    assert res.status_code == 204
    assert client.get(f"/api/subscriptions/{sub['id']}", headers=headers).status_code == 404


def test_list_sorted_by_next_renewal(client, headers):
    create(client, headers, name="C", next_renewal_on="2027-03-01")
    create(client, headers, name="A", next_renewal_on="2026-12-01")
    create(client, headers, name="B", next_renewal_on="2027-01-10")

    res = client.get("/api/subscriptions", headers=headers)
    assert [s["name"] for s in res.json()["items"]] == ["A", "B", "C"]


def test_summary_empty(client, headers):
    res = client.get("/api/subscriptions", headers=headers)
    assert res.json() == {
        "items": [],
        "summary": {"monthly_equivalent_total": 0.0, "annual_total": 0},
    }


def test_summary_monthly_equivalent_and_annual_actual(client, headers):
    create(client, headers, name="Netflix", amount=1490, cycle="monthly")
    create(client, headers, name="Spotify", amount=980, cycle="monthly")
    create(client, headers, name="Amazon Prime", amount=5900, cycle="yearly")
    create(client, headers, name="iCloud", amount=1300, cycle="yearly")

    summary = client.get("/api/subscriptions", headers=headers).json()["summary"]
    # 月額換算：1490 + 980 + (5900 + 1300) / 12 = 2470 + 600 = 3070.0
    assert summary["monthly_equivalent_total"] == 3070.0
    # 年間実額：(1490 + 980) × 12 + 5900 + 1300 = 29640 + 7200 = 36840
    assert summary["annual_total"] == 36840


def test_summary_rounds_to_one_decimal(client, headers):
    create(client, headers, name="Monthly", amount=500, cycle="monthly")
    create(client, headers, name="Yearly A", amount=1000, cycle="yearly")
    create(client, headers, name="Yearly B", amount=100, cycle="yearly")

    summary = client.get("/api/subscriptions", headers=headers).json()["summary"]
    # 年額は合計してから 12 で割る：500 + 1100 / 12 = 591.666... → 591.7
    assert summary["monthly_equivalent_total"] == 591.7
    # 月額換算×12（7100.4）ではなく実額
    assert summary["annual_total"] == 500 * 12 + 1100


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount": 0},
        {"amount": -100},
        {"amount": 2_147_483_648},
        {"cycle": "weekly"},
        {"name": ""},
        {"memo": "x" * 501},
        {"next_renewal_on": "not-a-date"},
    ],
)
def test_create_invalid_input_returns_422(client, headers, overrides):
    res = client.post("/api/subscriptions", json=payload(**overrides), headers=headers)
    assert res.status_code == 422
    assert "detail" in res.json()


def test_create_missing_fields_returns_422(client, headers):
    assert client.post("/api/subscriptions", json={}, headers=headers).status_code == 422
    data = payload()
    del data["name"]
    assert client.post("/api/subscriptions", json=data, headers=headers).status_code == 422


def test_summary_rounds_half_up(client, headers):
    # 年額 3 円 → 月額換算 3 / 12 = 0.25。ROUND_HALF_UP なら 0.3、
    # float の round()（偶数丸め）なら 0.2 になるので見分けられる
    create(client, headers, name="Tiny", amount=3, cycle="yearly")
    summary = client.get("/api/subscriptions", headers=headers).json()["summary"]
    assert summary["monthly_equivalent_total"] == 0.3
    assert summary["annual_total"] == 3


def test_patch_cycle_changes_summary(client, headers):
    sub = create(client, headers, name="Service", amount=1200, cycle="monthly")
    summary = client.get("/api/subscriptions", headers=headers).json()["summary"]
    assert summary == {"monthly_equivalent_total": 1200.0, "annual_total": 14400}

    res = client.patch(f"/api/subscriptions/{sub['id']}", json={"cycle": "yearly"}, headers=headers)
    assert res.status_code == 200
    summary = client.get("/api/subscriptions", headers=headers).json()["summary"]
    assert summary == {"monthly_equivalent_total": 100.0, "annual_total": 1200}


@pytest.mark.parametrize(
    "body", [{"amount": 0}, {"cycle": "daily"}, {"name": None}, {"amount": None}]
)
def test_patch_invalid_input_returns_422(client, headers, body):
    sub = create(client, headers)
    res = client.patch(f"/api/subscriptions/{sub['id']}", json=body, headers=headers)
    assert res.status_code == 422


def test_other_users_data_is_hidden(client, headers, auth_headers):
    sub = create(client, headers, amount=1000)
    other = auth_headers("mallory@example.com")
    create(client, other, name="Other", amount=300)

    url = f"/api/subscriptions/{sub['id']}"
    assert client.get(url, headers=other).status_code == 404
    assert client.patch(url, json={"amount": 1}, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404

    res = client.get("/api/subscriptions", headers=other).json()
    assert [s["name"] for s in res["items"]] == ["Other"]
    assert res["summary"] == {"monthly_equivalent_total": 300.0, "annual_total": 3600}

    # 本人のデータは変更されていない
    assert client.get(url, headers=headers).json()["amount"] == 1000
