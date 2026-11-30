def test_create_and_list_project(client, alice, project):
    assert project["name"] == "P1"
    r = client.get("/api/projects", headers=alice)
    assert r.status_code == 200
    assert [p["id"] for p in r.json()] == [project["id"]]


def test_project_detail_includes_owner_as_member(client, alice, project):
    r = client.get(f"/api/projects/{project['id']}", headers=alice)
    assert r.status_code == 200
    assert [m["email"] for m in r.json()["members"]] == ["alice@example.com"]


def test_create_project_validation(client, alice):
    assert client.post("/api/projects", json={"name": ""}, headers=alice).status_code == 422
    assert client.post("/api/projects", json={"name": "   "}, headers=alice).status_code == 422
    assert client.post("/api/projects", json={"name": " P "}, headers=alice).json()["name"] == "P"


def test_non_member_cannot_see_project(client, bob, project):
    pid = project["id"]
    assert client.get("/api/projects", headers=bob).json() == []
    r = client.get(f"/api/projects/{pid}", headers=bob)
    assert r.status_code == 404
    assert r.json()["detail"] == "Project not found"
    # indistinguishable from a project that really does not exist
    assert client.get("/api/projects/9999", headers=bob).json() == r.json()
    assert client.delete(f"/api/projects/{pid}", headers=bob).status_code == 404
    assert client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com"}, headers=bob).status_code == 404
    assert client.get(f"/api/projects/{pid}/tasks", headers=bob).status_code == 404
    assert client.post(f"/api/projects/{pid}/tasks", json={"title": "x"}, headers=bob).status_code == 404


def test_add_member_then_member_can_see(client, alice, bob, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com"}, headers=alice)
    assert r.status_code == 201
    assert r.json()["email"] == "bob@example.com"
    assert client.get(f"/api/projects/{pid}", headers=bob).status_code == 200
    assert [p["id"] for p in client.get("/api/projects", headers=bob).json()] == [pid]


def test_add_member_unknown_email(client, alice, project):
    r = client.post(f"/api/projects/{project['id']}/members", json={"email": "ghost@example.com"}, headers=alice)
    assert r.status_code == 404
    assert r.json()["detail"] == "User not found"


def test_add_member_duplicate(client, alice, bob, project):
    url = f"/api/projects/{project['id']}/members"
    client.post(url, json={"email": "bob@example.com"}, headers=alice)
    assert client.post(url, json={"email": "bob@example.com"}, headers=alice).status_code == 409


def test_only_owner_can_add_member_or_delete(client, alice, bob, make_user, project):
    pid = project["id"]
    make_user("carol@example.com")
    client.post(f"/api/projects/{pid}/members", json={"email": "bob@example.com"}, headers=alice)
    r = client.post(f"/api/projects/{pid}/members", json={"email": "carol@example.com"}, headers=bob)
    assert r.status_code == 403
    assert client.delete(f"/api/projects/{pid}", headers=bob).status_code == 403


def test_owner_deletes_project_cascades(client, alice, project):
    pid = project["id"]
    task = client.post(f"/api/projects/{pid}/tasks", json={"title": "t"}, headers=alice).json()
    client.post(f"/api/tasks/{task['id']}/comments", json={"body": "c"}, headers=alice)
    assert client.delete(f"/api/projects/{pid}", headers=alice).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=alice).status_code == 404
    assert client.get(f"/api/tasks/{task['id']}", headers=alice).status_code == 404
