import pytest


@pytest.fixture
def task(client, alice, project):
    return client.post(f"/api/projects/{project['id']}/tasks", json={"title": "T"}, headers=alice).json()


def test_post_and_list_comments(client, alice, bob, project, task):
    client.post(f"/api/projects/{project['id']}/members", json={"email": "bob@example.com"}, headers=alice)
    url = f"/api/tasks/{task['id']}/comments"
    r = client.post(url, json={"body": "first"}, headers=alice)
    assert r.status_code == 201
    assert r.json()["body"] == "first" and r.json()["task_id"] == task["id"]
    assert client.post(url, json={"body": "second"}, headers=bob).status_code == 201

    comments = client.get(url, headers=bob).json()
    assert [c["body"] for c in comments] == ["first", "second"]
    assert comments[0]["author_id"] != comments[1]["author_id"]


def test_empty_comment_rejected(client, alice, task):
    url = f"/api/tasks/{task['id']}/comments"
    assert client.post(url, json={"body": ""}, headers=alice).status_code == 422
    assert client.post(url, json={"body": "  \n "}, headers=alice).status_code == 422


def test_datetimes_are_utc_and_same_on_post_and_get(client, alice, project, task):
    # regression: SQLite drops tzinfo, so GET used to return naive datetimes while POST had +00:00
    url = f"/api/tasks/{task['id']}/comments"
    posted = client.post(url, json={"body": "c"}, headers=alice).json()
    listed = client.get(url, headers=alice).json()[0]
    assert posted["created_at"] == listed["created_at"]
    assert posted["created_at"].endswith(("Z", "+00:00"))

    fetched = client.get(f"/api/tasks/{task['id']}", headers=alice).json()
    for key in ("created_at", "updated_at"):
        assert fetched[key] == task[key] and fetched[key].endswith(("Z", "+00:00"))
    detail = client.get(f"/api/projects/{project['id']}", headers=alice).json()
    assert detail["created_at"] == project["created_at"] and detail["created_at"].endswith(("Z", "+00:00"))


def test_non_member_cannot_read_or_post_comments(client, alice, bob, task):
    url = f"/api/tasks/{task['id']}/comments"
    client.post(url, json={"body": "secret"}, headers=alice)
    assert client.get(url, headers=bob).status_code == 404
    assert client.post(url, json={"body": "spam"}, headers=bob).status_code == 404
    assert [c["body"] for c in client.get(url, headers=alice).json()] == ["secret"]


def test_comments_on_missing_task(client, alice):
    assert client.get("/api/tasks/9999/comments", headers=alice).status_code == 404
