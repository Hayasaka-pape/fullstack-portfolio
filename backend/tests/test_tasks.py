import pytest


@pytest.fixture
def bob_member(client, alice, bob, project):
    client.post(f"/api/projects/{project['id']}/members", json={"email": "bob@example.com"}, headers=alice)
    return bob


def user_id(client, headers, project_id, email):
    members = client.get(f"/api/projects/{project_id}", headers=headers).json()["members"]
    return next(m["id"] for m in members if m["email"] == email)


def test_create_task_defaults(client, alice, project):
    r = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T1"}, headers=alice)
    assert r.status_code == 201
    t = r.json()
    assert t["status"] == "todo" and t["priority"] == "medium"
    assert t["assignee_id"] is None and t["due_date"] is None
    assert t["project_id"] == project["id"]


def test_create_task_full(client, alice, bob_member, project):
    pid = project["id"]
    bob_id = user_id(client, alice, pid, "bob@example.com")
    body = {"title": "T", "description": "d", "status": "doing", "priority": "high",
            "assignee_id": bob_id, "due_date": "2026-12-31"}
    t = client.post(f"/api/projects/{pid}/tasks", json=body, headers=alice).json()
    assert {k: t[k] for k in body} == body


@pytest.mark.parametrize("body", [{"title": ""}, {"title": "x", "status": "bogus"},
                                  {"title": "x", "priority": "urgent"}, {"title": "x", "due_date": "nope"}])
def test_create_task_validation(client, alice, project, body):
    assert client.post(f"/api/projects/{project['id']}/tasks", json=body, headers=alice).status_code == 422


def test_assignee_must_be_member(client, alice, project):
    pid = project["id"]
    # bob exists but is not a member
    r = client.post("/api/auth/register", json={"email": "bob@example.com", "name": "Bob", "password": "password123"})
    bob_id = r.json()["id"]
    r = client.post(f"/api/projects/{pid}/tasks", json={"title": "x", "assignee_id": bob_id}, headers=alice)
    assert r.status_code == 422
    assert r.json()["detail"] == "Assignee must be a project member"
    t = client.post(f"/api/projects/{pid}/tasks", json={"title": "x"}, headers=alice).json()
    assert client.patch(f"/api/tasks/{t['id']}", json={"assignee_id": bob_id}, headers=alice).status_code == 422


def test_blank_title_rejected_and_whitespace_stripped(client, alice, project):
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/tasks", json={"title": "   "}, headers=alice).status_code == 422
    t = client.post(f"/api/projects/{pid}/tasks", json={"title": "  T  "}, headers=alice).json()
    assert t["title"] == "T"
    assert client.patch(f"/api/tasks/{t['id']}", json={"title": " "}, headers=alice).status_code == 422


def test_get_update_delete_task(client, alice, project):
    t = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=alice).json()
    url = f"/api/tasks/{t['id']}"
    assert client.get(url, headers=alice).json()["title"] == "T"

    r = client.patch(url, json={"status": "done", "title": "T2", "due_date": "2027-01-01"}, headers=alice)
    assert r.status_code == 200
    u = r.json()
    assert u["status"] == "done" and u["title"] == "T2" and u["due_date"] == "2027-01-01"
    assert u["priority"] == "medium"  # untouched field kept

    assert client.patch(url, json={"due_date": None}, headers=alice).json()["due_date"] is None
    assert client.patch(url, json={"title": None}, headers=alice).status_code == 422
    assert client.patch(url, json={"status": "bogus"}, headers=alice).status_code == 422

    assert client.delete(url, headers=alice).status_code == 204
    assert client.get(url, headers=alice).status_code == 404


def test_unassign_task(client, alice, bob_member, project):
    pid = project["id"]
    bob_id = user_id(client, alice, pid, "bob@example.com")
    t = client.post(f"/api/projects/{pid}/tasks", json={"title": "T", "assignee_id": bob_id}, headers=alice).json()
    r = client.patch(f"/api/tasks/{t['id']}", json={"assignee_id": None}, headers=alice)
    assert r.json()["assignee_id"] is None


def test_member_can_operate_tasks(client, alice, bob_member, project):
    t = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=bob_member)
    assert t.status_code == 201
    assert client.patch(f"/api/tasks/{t.json()['id']}", json={"status": "doing"}, headers=alice).status_code == 200


def test_non_member_cannot_access_task(client, alice, bob, project):
    t = client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=alice).json()
    url = f"/api/tasks/{t['id']}"
    for r in (client.get(url, headers=bob),
              client.patch(url, json={"title": "hacked"}, headers=bob),
              client.delete(url, headers=bob)):
        assert r.status_code == 404
        assert r.json()["detail"] == "Task not found"
    assert client.get(url, headers=alice).json()["title"] == "T"  # unchanged, not deleted
    assert client.get("/api/tasks/9999", headers=alice).status_code == 404


def test_filter_and_paging(client, alice, bob_member, project):
    pid = project["id"]
    bob_id = user_id(client, alice, pid, "bob@example.com")
    url = f"/api/projects/{pid}/tasks"
    for i in range(5):
        client.post(url, json={"title": f"todo{i}"}, headers=alice)
    for i in range(3):
        client.post(url, json={"title": f"doing{i}", "status": "doing", "assignee_id": bob_id}, headers=alice)
    client.post(url, json={"title": "done-bob", "status": "done", "assignee_id": bob_id}, headers=alice)

    all_ = client.get(url, headers=alice).json()
    assert all_["total"] == 9 and len(all_["items"]) == 9

    r = client.get(url, params={"status": "doing"}, headers=alice).json()
    assert r["total"] == 3 and all(t["status"] == "doing" for t in r["items"])

    r = client.get(url, params={"assignee_id": bob_id}, headers=alice).json()
    assert r["total"] == 4 and all(t["assignee_id"] == bob_id for t in r["items"])

    r = client.get(url, params={"status": "done", "assignee_id": bob_id}, headers=alice).json()
    assert [t["title"] for t in r["items"]] == ["done-bob"]

    p1 = client.get(url, params={"limit": 2, "offset": 0}, headers=alice).json()
    p2 = client.get(url, params={"limit": 2, "offset": 2}, headers=alice).json()
    assert p1["total"] == p2["total"] == 9
    assert [t["title"] for t in p1["items"]] == ["todo0", "todo1"]
    assert [t["title"] for t in p2["items"]] == ["todo2", "todo3"]

    r = client.get(url, params={"status": "todo", "limit": 2, "offset": 4}, headers=alice).json()
    assert r["total"] == 5 and [t["title"] for t in r["items"]] == ["todo4"]

    assert client.get(url, params={"offset": 100}, headers=alice).json()["items"] == []


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"status": "bogus"}])
def test_list_query_validation(client, alice, project, params):
    assert client.get(f"/api/projects/{project['id']}/tasks", params=params, headers=alice).status_code == 422


def test_tasks_isolated_between_projects(client, alice, project):
    other = client.post("/api/projects", json={"name": "P2"}, headers=alice).json()
    client.post(f"/api/projects/{project['id']}/tasks", json={"title": "in-p1"}, headers=alice)
    r = client.get(f"/api/projects/{other['id']}/tasks", headers=alice).json()
    assert r == {"items": [], "total": 0}
