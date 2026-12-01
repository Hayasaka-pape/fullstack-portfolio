from sqlalchemy import event

from app.db import engine

FIELDS = "id title description instructions minutes author tags { id name } ingredients { id name amount }"

CREATE = f"""
mutation ($input: RecipeInput!) {{ createRecipe(input: $input) {{ {FIELDS} }} }}
"""
UPDATE = f"""
mutation ($id: Int!, $input: RecipeInput!) {{ updateRecipe(id: $id, input: $input) {{ {FIELDS} }} }}
"""
DELETE = "mutation ($id: Int!) { deleteRecipe(id: $id) }"
GET = f"query ($id: Int!) {{ recipe(id: $id) {{ {FIELDS} }} }}"
LIST = f"query ($author: String, $tag: String) {{ recipes(author: $author, tag: $tag) {{ {FIELDS} }} }}"


def recipe_input(title="肉じゃが", author="alice", tags=("和食", "煮物"), ingredients=None):
    return {
        "title": title,
        "description": "家庭の味",
        "instructions": "切って煮る",
        "minutes": 30,
        "author": author,
        "tags": list(tags),
        "ingredients": ingredients
        # 名前順と逆の並びにしておく（牛肉 U+725B > じゃがいも U+3058）。
        # sort_order 順に返ることを確かめるため。
        or [{"name": "牛肉", "amount": "200g"}, {"name": "じゃがいも", "amount": "3個"}],
    }


def create(gql, **kwargs):
    res = gql(CREATE, input=recipe_input(**kwargs))
    assert "errors" not in res
    return res["data"]["createRecipe"]


def test_create_returns_tags_and_ingredients_in_order(gql):
    r = create(gql)
    assert r["title"] == "肉じゃが"
    assert r["minutes"] == 30
    assert [t["name"] for t in r["tags"]] == ["和食", "煮物"]
    assert [(i["name"], i["amount"]) for i in r["ingredients"]] == [
        ("牛肉", "200g"),
        ("じゃがいも", "3個"),
    ]


def test_tags_are_reused_by_name(gql):
    a = create(gql, tags=["和食"])
    b = create(gql, title="味噌汁", tags=["和食", "和食", " 汁物 "])
    assert a["tags"][0]["id"] == b["tags"][0]["id"]
    assert [t["name"] for t in b["tags"]] == ["和食", "汁物"]


def test_get_recipe_by_id_and_missing_is_null(gql):
    r = create(gql)
    got = gql(GET, id=r["id"])["data"]["recipe"]
    assert got == r
    res = gql(GET, id=9999)
    assert res["data"]["recipe"] is None
    assert "errors" not in res


def test_list_and_filter_by_author_and_tag(gql):
    create(gql, title="肉じゃが", author="alice", tags=["和食"])
    create(gql, title="カレー", author="bob", tags=["洋食", "スパイス"])
    create(gql, title="親子丼", author="bob", tags=["和食"])

    def titles(**args):
        return [r["title"] for r in gql(LIST, **args)["data"]["recipes"]]

    assert titles() == ["肉じゃが", "カレー", "親子丼"]
    assert titles(author="bob") == ["カレー", "親子丼"]
    assert titles(tag="和食") == ["肉じゃが", "親子丼"]
    assert titles(author="bob", tag="和食") == ["親子丼"]
    assert titles(tag="存在しない") == []
    # 絞り込みの引数の前後の空白は除いて比較する（作成時の保存と揃える）
    assert titles(tag=" 和食 ") == ["肉じゃが", "親子丼"]
    assert titles(author=" bob ") == ["カレー", "親子丼"]


def test_update_replaces_fields_tags_and_ingredients(gql):
    r = create(gql)
    res = gql(
        UPDATE,
        id=r["id"],
        input=recipe_input(
            title="肉じゃが改",
            tags=["時短"],
            ingredients=[
                {"name": "豚肉", "amount": "150g"},
                {"name": "にんじん", "amount": "1本"},
            ],
        ),
    )
    assert "errors" not in res
    u = res["data"]["updateRecipe"]
    assert u["id"] == r["id"]
    assert u["title"] == "肉じゃが改"
    assert [t["name"] for t in u["tags"]] == ["時短"]
    # 入力順（豚肉→にんじん）が保たれること。名前順なら にんじん が先になる
    assert [(i["name"], i["amount"]) for i in u["ingredients"]] == [
        ("豚肉", "150g"),
        ("にんじん", "1本"),
    ]
    assert gql(GET, id=r["id"])["data"]["recipe"] == u


def test_delete_removes_related_rows_but_keeps_tags(gql):
    from sqlalchemy import text

    r = create(gql, tags=["和食"])
    assert gql(DELETE, id=r["id"])["data"]["deleteRecipe"] is True
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM ingredients")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM recipe_tags")).scalar_one() == 0
        # タグ自体は残る（他レシピでの再利用のため）
        assert conn.execute(text("SELECT count(*) FROM tags")).scalar_one() == 1


def test_update_missing_id_is_error(gql):
    res = gql(UPDATE, id=9999, input=recipe_input())
    assert res["data"] is None
    assert "Recipe 9999 not found" in res["errors"][0]["message"]


def test_delete_and_missing_id_is_error(gql):
    r = create(gql)
    assert gql(DELETE, id=r["id"])["data"]["deleteRecipe"] is True
    assert gql(GET, id=r["id"])["data"]["recipe"] is None
    res = gql(DELETE, id=r["id"])
    assert res["data"] is None
    assert f"Recipe {r['id']} not found" in res["errors"][0]["message"]


def count_list_queries(gql):
    statements = []

    def on_execute(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", on_execute)
    try:
        res = gql(LIST)
    finally:
        event.remove(engine, "before_cursor_execute", on_execute)
    assert "errors" not in res
    return len(res["data"]["recipes"]), len(statements)


def test_list_query_count_does_not_grow_with_rows(gql):
    for n in range(2):
        create(gql, title=f"r{n}", tags=[f"t{n}"])
    rows_small, queries_small = count_list_queries(gql)

    for n in range(2, 20):
        create(gql, title=f"r{n}", tags=[f"t{n}"])
    rows_large, queries_large = count_list_queries(gql)

    assert (rows_small, rows_large) == (2, 20)
    # recipes 1 本 + selectinload（ingredients, tags）各 1 本。件数に依存しない
    assert queries_large == queries_small <= 3
