def test_create_list_and_get_resource(client, alice):
    r = client.post("/api/resources", json={"name": "会議室A", "description": "6名"}, headers=alice)
    assert r.status_code == 201
    rid = r.json()["id"]

    listed = client.get("/api/resources", headers=alice).json()
    assert [x["name"] for x in listed] == ["会議室A"]

    detail = client.get(f"/api/resources/{rid}", headers=alice).json()
    assert detail["name"] == "会議室A"
    assert detail["description"] == "6名"


def test_any_logged_in_user_can_create_resource(client, bob):
    assert client.post("/api/resources", json={"name": "担当:佐藤"}, headers=bob).status_code == 201


def test_resource_name_required(client, alice):
    assert client.post("/api/resources", json={"name": ""}, headers=alice).status_code == 422


def test_unknown_resource_is_404(client, alice):
    assert client.get("/api/resources/999", headers=alice).status_code == 404
    assert client.get("/api/resources/999/reservations?date=2030-01-01", headers=alice).status_code == 404
