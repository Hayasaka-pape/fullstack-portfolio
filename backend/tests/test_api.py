import csv
import io

import pytest
from sqlalchemy import select

from app.models import User


def make_category(client, headers, name):
    r = client.post("/api/categories", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_expense(client, headers, category_id, amount, date, memo=None):
    body = {"amount": amount, "date": date, "category_id": category_id, "memo": memo}
    r = client.post("/api/expenses", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ============ 認証 ============
def test_register_and_login(client, db_session_factory):
    r = client.post("/api/auth/register", json={"email": "A@Example.com", "name": "A", "password": "password123"})
    assert r.status_code == 201
    assert r.json()["email"] == "a@example.com"
    assert "password" not in r.json() and "password_hash" not in r.json()

    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"

    with db_session_factory() as db:
        user = db.scalar(select(User))
        assert user.password_hash != "password123"
        assert user.password_hash.startswith("pbkdf2_sha256$")


def test_register_duplicate_email_409(client):
    body = {"email": "a@example.com", "name": "A", "password": "password123"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    r = client.post("/api/auth/register", json=body)
    assert r.status_code == 409
    assert "detail" in r.json()


def test_register_validation(client):
    r = client.post("/api/auth/register", json={"email": "not-an-email", "name": "A", "password": "password123"})
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={"email": "a@example.com", "name": "A", "password": "short"})
    assert r.status_code == 422


def test_login_wrong_password_401(client, alice):
    r = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "password123"})
    assert r.status_code == 401


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/categories"),
        ("get", "/api/expenses"),
        ("get", "/api/summary?month=2026-11"),
        ("get", "/api/expenses/export?month=2026-11"),
    ],
)
def test_requires_auth(client, method, path):
    assert getattr(client, method)(path).status_code == 401
    bad = {"Authorization": "Bearer invalid.token.value"}
    assert getattr(client, method)(path, headers=bad).status_code == 401


# ============ カテゴリ ============
def test_category_create_list_delete(client, alice):
    food = make_category(client, alice, "食費")
    make_category(client, alice, "交通費")
    r = client.get("/api/categories", headers=alice)
    assert r.status_code == 200
    assert sorted(c["name"] for c in r.json()) == ["交通費", "食費"]

    assert client.delete(f"/api/categories/{food}", headers=alice).status_code == 204
    assert [c["name"] for c in client.get("/api/categories", headers=alice).json()] == ["交通費"]


def test_category_duplicate_409(client, alice):
    make_category(client, alice, "食費")
    r = client.post("/api/categories", json={"name": "食費"}, headers=alice)
    assert r.status_code == 409
    r = client.post("/api/categories", json={"name": " 食費 "}, headers=alice)
    assert r.status_code == 409


def test_category_same_name_other_user_ok(client, alice, bob):
    make_category(client, alice, "食費")
    make_category(client, bob, "食費")


def test_category_empty_name_422(client, alice):
    assert client.post("/api/categories", json={"name": "  "}, headers=alice).status_code == 422


def test_category_delete_with_expenses_409(client, alice):
    food = make_category(client, alice, "食費")
    exp = make_expense(client, alice, food, 500, "2026-11-10")
    r = client.delete(f"/api/categories/{food}", headers=alice)
    assert r.status_code == 409
    assert "detail" in r.json()
    # 支出を消せば削除できる
    assert client.delete(f"/api/expenses/{exp}", headers=alice).status_code == 204
    assert client.delete(f"/api/categories/{food}", headers=alice).status_code == 204


def test_category_delete_not_found_404(client, alice):
    assert client.delete("/api/categories/9999", headers=alice).status_code == 404


# ============ 支出 CRUD ============
def test_expense_crud(client, alice):
    food = make_category(client, alice, "食費")
    fun = make_category(client, alice, "娯楽")

    r = client.post(
        "/api/expenses",
        json={"amount": 1200, "date": "2026-11-05", "category_id": food, "memo": "ランチ"},
        headers=alice,
    )
    assert r.status_code == 201
    exp = r.json()
    assert exp == {"id": exp["id"], "amount": 1200, "date": "2026-11-05", "category_id": food, "memo": "ランチ"}

    # メモは任意
    r = client.post("/api/expenses", json={"amount": 300, "date": "2026-11-06", "category_id": food}, headers=alice)
    assert r.status_code == 201
    assert r.json()["memo"] is None

    # 部分更新
    r = client.patch(f"/api/expenses/{exp['id']}", json={"amount": 1500, "category_id": fun}, headers=alice)
    assert r.status_code == 200
    assert r.json()["amount"] == 1500
    assert r.json()["category_id"] == fun
    assert r.json()["memo"] == "ランチ"
    assert r.json()["date"] == "2026-11-05"

    assert client.delete(f"/api/expenses/{exp['id']}", headers=alice).status_code == 204
    assert client.delete(f"/api/expenses/{exp['id']}", headers=alice).status_code == 404
    assert len(client.get("/api/expenses", headers=alice).json()) == 1


@pytest.mark.parametrize("amount", [0, -1, -1000])
def test_expense_amount_must_be_positive_422(client, alice, amount):
    food = make_category(client, alice, "食費")
    body = {"amount": amount, "date": "2026-11-05", "category_id": food}
    assert client.post("/api/expenses", json=body, headers=alice).status_code == 422

    exp = make_expense(client, alice, food, 100, "2026-11-05")
    assert client.patch(f"/api/expenses/{exp}", json={"amount": amount}, headers=alice).status_code == 422


def test_expense_amount_over_limit_422(client, alice):
    food = make_category(client, alice, "食費")
    body = {"amount": 100_000_001, "date": "2026-11-05", "category_id": food}
    assert client.post("/api/expenses", json=body, headers=alice).status_code == 422

    exp = make_expense(client, alice, food, 100_000_000, "2026-11-05")  # 上限ちょうどは通る
    assert client.patch(f"/api/expenses/{exp}", json={"amount": 100_000_001}, headers=alice).status_code == 422


def test_expense_amount_must_be_integer_422(client, alice):
    food = make_category(client, alice, "食費")
    body = {"amount": 10.5, "date": "2026-11-05", "category_id": food}
    assert client.post("/api/expenses", json=body, headers=alice).status_code == 422


def test_expense_patch_null_required_field_422(client, alice):
    food = make_category(client, alice, "食費")
    exp = make_expense(client, alice, food, 100, "2026-11-05", "x")
    assert client.patch(f"/api/expenses/{exp}", json={"amount": None}, headers=alice).status_code == 422
    # memo は任意項目なので null でクリアできる
    r = client.patch(f"/api/expenses/{exp}", json={"memo": None}, headers=alice)
    assert r.status_code == 200 and r.json()["memo"] is None


def test_expense_unknown_category_404(client, alice):
    body = {"amount": 100, "date": "2026-11-05", "category_id": 9999}
    assert client.post("/api/expenses", json=body, headers=alice).status_code == 404


def test_expense_list_sorted_desc_and_category_filter(client, alice):
    food = make_category(client, alice, "食費")
    fun = make_category(client, alice, "娯楽")
    make_expense(client, alice, food, 100, "2026-11-03")
    make_expense(client, alice, fun, 200, "2026-11-20")
    make_expense(client, alice, food, 300, "2026-11-10")

    dates = [e["date"] for e in client.get("/api/expenses", headers=alice).json()]
    assert dates == ["2026-11-20", "2026-11-10", "2026-11-03"]

    r = client.get(f"/api/expenses?category_id={food}", headers=alice)
    assert [e["amount"] for e in r.json()] == [300, 100]

    r = client.get(f"/api/expenses?month=2026-11&category_id={fun}", headers=alice)
    assert [e["amount"] for e in r.json()] == [200]


# ============ 月絞り込みの境界 ============
def test_month_filter_boundaries(client, alice):
    food = make_category(client, alice, "食費")
    make_expense(client, alice, food, 1, "2026-10-31")  # 前月末
    make_expense(client, alice, food, 2, "2026-11-01")  # 月初
    make_expense(client, alice, food, 3, "2026-11-30")  # 月末
    make_expense(client, alice, food, 4, "2026-12-01")  # 翌月初

    r = client.get("/api/expenses?month=2026-11", headers=alice)
    assert r.status_code == 200
    assert [(e["date"], e["amount"]) for e in r.json()] == [("2026-11-30", 3), ("2026-11-01", 2)]


def test_month_filter_year_and_leap_boundaries(client, alice):
    food = make_category(client, alice, "食費")
    make_expense(client, alice, food, 1, "2026-12-31")
    make_expense(client, alice, food, 2, "2027-01-01")
    make_expense(client, alice, food, 3, "2028-02-29")  # うるう年の月末
    make_expense(client, alice, food, 4, "2028-03-01")

    assert [e["amount"] for e in client.get("/api/expenses?month=2026-12", headers=alice).json()] == [1]
    assert [e["amount"] for e in client.get("/api/expenses?month=2027-01", headers=alice).json()] == [2]
    assert [e["amount"] for e in client.get("/api/expenses?month=2028-02", headers=alice).json()] == [3]


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "202611", "2026-00", "abc"])
def test_invalid_month_422(client, alice, month):
    assert client.get(f"/api/expenses?month={month}", headers=alice).status_code == 422
    assert client.get(f"/api/summary?month={month}", headers=alice).status_code == 422
    assert client.get(f"/api/expenses/export?month={month}", headers=alice).status_code == 422


# ============ 月次サマリ ============
@pytest.fixture
def summary_data(client, alice, bob):
    food = make_category(client, alice, "食費")
    rent = make_category(client, alice, "家賃")
    fun = make_category(client, alice, "娯楽")
    # 2026-10（前月）: 合計 51000 / 2件
    make_expense(client, alice, rent, 50000, "2026-10-01")
    make_expense(client, alice, food, 1000, "2026-10-31")
    # 2026-11（当月）: 合計 69500 / 4件
    make_expense(client, alice, food, 3000, "2026-11-01", "朝市")
    make_expense(client, alice, rent, 60000, "2026-11-15")
    make_expense(client, alice, fun, 4500, "2026-11-20", "映画, ポップコーン")
    make_expense(client, alice, food, 2000, "2026-11-30")
    # 2026-12（翌月）: 当月に混ざってはいけない
    make_expense(client, alice, food, 9999, "2026-12-01")
    # 他人のデータ: 混ざってはいけない
    bob_cat = make_category(client, bob, "食費")
    make_expense(client, bob, bob_cat, 100000, "2026-11-15", "bob")
    return {"food": food, "rent": rent, "fun": fun}


def test_summary_totals_and_by_category(client, alice, summary_data):
    r = client.get("/api/summary?month=2026-11", headers=alice)
    assert r.status_code == 200
    s = r.json()
    assert s["month"] == "2026-11"
    assert s["total"] == 69500
    assert s["count"] == 4
    assert s["by_category"] == [
        {"category_id": summary_data["rent"], "name": "家賃", "total": 60000, "count": 1},
        {"category_id": summary_data["food"], "name": "食費", "total": 5000, "count": 2},
        {"category_id": summary_data["fun"], "name": "娯楽", "total": 4500, "count": 1},
    ]
    assert sum(c["total"] for c in s["by_category"]) == s["total"]


def test_summary_previous_month_increase(client, alice, summary_data):
    prev = client.get("/api/summary?month=2026-11", headers=alice).json()["previous"]
    # 増減率 = (69500 - 51000) / 51000 * 100 = 36.27... → 36.3
    assert prev == {"month": "2026-10", "total": 51000, "diff": 18500, "change_rate": 36.3}


def test_summary_previous_month_decrease(client, alice, summary_data):
    s = client.get("/api/summary?month=2026-12", headers=alice).json()
    assert s["total"] == 9999 and s["count"] == 1
    # (9999 - 69500) / 69500 * 100 = -85.61... → -85.6
    assert s["previous"] == {"month": "2026-11", "total": 69500, "diff": -59501, "change_rate": -85.6}


def test_summary_previous_is_null_without_data(client, alice, summary_data):
    s = client.get("/api/summary?month=2026-10", headers=alice).json()
    assert s["total"] == 51000
    assert s["previous"] is None


def test_summary_empty_month(client, alice, summary_data):
    s = client.get("/api/summary?month=2027-03", headers=alice).json()
    assert s == {"month": "2027-03", "total": 0, "count": 0, "by_category": [], "previous": None}


def test_summary_previous_across_year(client, alice, summary_data):
    make_expense(client, alice, summary_data["food"], 300, "2027-01-05")
    s = client.get("/api/summary?month=2027-01", headers=alice).json()
    # (300 - 9999) / 9999 * 100 = -96.99... → -97.0
    assert s["previous"] == {"month": "2026-12", "total": 9999, "diff": -9699, "change_rate": -97.0}


def test_summary_month_required(client, alice):
    assert client.get("/api/summary", headers=alice).status_code == 422


# ============ CSV エクスポート ============
def test_export_csv(client, alice, summary_data):
    r = client.get("/api/expenses/export?month=2026-11", headers=alice)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'filename="expenses-2026-11.csv"' in r.headers["content-disposition"]
    assert r.headers["content-disposition"].startswith("attachment")

    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows == [
        ["date", "category", "amount", "memo"],
        ["2026-11-01", "食費", "3000", "朝市"],
        ["2026-11-15", "家賃", "60000", ""],
        ["2026-11-20", "娯楽", "4500", "映画, ポップコーン"],
        ["2026-11-30", "食費", "2000", ""],
    ]
    # カンマを含むメモはクォートされる
    assert '"映画, ポップコーン"' in r.text


def test_export_empty_month_has_header_only(client, alice):
    r = client.get("/api/expenses/export?month=2026-01", headers=alice)
    assert r.status_code == 200
    assert r.text == "date,category,amount,memo\n"


def test_export_route_not_shadowed_by_id_routes(client, alice):
    # /api/expenses/export が /api/expenses/{id} と競合していないこと
    assert client.get("/api/expenses/export", headers=alice).status_code == 422  # month 必須
    assert client.patch("/api/expenses/export", json={}, headers=alice).status_code in (405, 422)


# ============ 他人のデータが見えない ============
def test_other_users_data_is_hidden(client, alice, bob, summary_data):
    bob_cat = client.get("/api/categories", headers=bob).json()[0]["id"]
    bob_exp = client.get("/api/expenses", headers=bob).json()[0]["id"]

    # 一覧に出ない
    assert all(c["id"] != bob_cat for c in client.get("/api/categories", headers=alice).json())
    assert all(e["id"] != bob_exp for e in client.get("/api/expenses", headers=alice).json())
    assert client.get(f"/api/expenses?category_id={bob_cat}", headers=alice).json() == []

    # 他人のカテゴリ・支出の操作は 404 で隠す
    assert client.delete(f"/api/categories/{bob_cat}", headers=alice).status_code == 404
    assert client.patch(f"/api/expenses/{bob_exp}", json={"amount": 1}, headers=alice).status_code == 404
    assert client.delete(f"/api/expenses/{bob_exp}", headers=alice).status_code == 404
    body = {"amount": 100, "date": "2026-11-05", "category_id": bob_cat}
    assert client.post("/api/expenses", json=body, headers=alice).status_code == 404
    own = client.get("/api/expenses", headers=alice).json()[0]["id"]
    r = client.patch(f"/api/expenses/{own}", json={"category_id": bob_cat}, headers=alice)
    assert r.status_code == 404

    # 集計・CSV にも混ざらない（bob 側から見ても alice のデータは見えない）
    s = client.get("/api/summary?month=2026-11", headers=bob).json()
    assert s["total"] == 100000 and s["count"] == 1 and s["previous"] is None
    csv_text = client.get("/api/expenses/export?month=2026-11", headers=bob).text
    assert "朝市" not in csv_text and "bob" in csv_text

    # bob のデータは無傷
    assert client.get("/api/expenses", headers=bob).json()[0]["amount"] == 100000
