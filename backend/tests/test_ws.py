import time

import pytest
from starlette.websockets import WebSocketDisconnect


def ws_url(board_id):
    return f"/ws/boards/{board_id}"


def wait_scard(redis_db, key, expected, timeout=3.0):
    # 切断時の後片付け（shield 内の非同期クリーンアップ）は TestClient の
    # __exit__ 復帰より遅れて完了することがあるため、ポーリングで待つ。
    deadline = time.monotonic() + timeout
    while True:
        if redis_db.scard(key) == expected:
            return
        if time.monotonic() > deadline:
            assert redis_db.scard(key) == expected
        time.sleep(0.05)


def handshake(ws):
    """接続直後の history と、自分の接続による presence を受け取り、履歴を返す。"""
    history = ws.receive_json()
    assert history["type"] == "history"
    assert ws.receive_json()["type"] == "presence"
    return history["comments"]


def post(ws, body, name="サポーター"):
    ws.send_json({"type": "comment", "name": name, "body": body})


def test_history_is_sent_on_connect(client, board_id):
    with client.websocket_connect(ws_url(board_id)) as ws:
        assert handshake(ws) == []
        post(ws, "キックオフ！")
        assert ws.receive_json()["body"] == "キックオフ！"

    with client.websocket_connect(ws_url(board_id)) as ws:
        comments = handshake(ws)
    assert [(c["name"], c["body"]) for c in comments] == [("サポーター", "キックオフ！")]
    assert set(comments[0]) == {"id", "name", "body", "created_at"}


def test_comment_is_broadcast_to_other_connections(client, board_id):
    with client.websocket_connect(ws_url(board_id)) as a:
        handshake(a)
        with client.websocket_connect(ws_url(board_id)) as b:
            handshake(b)
            assert a.receive_json() == {"type": "presence", "count": 2}

            post(a, "ゴール！！", name="  ")
            for ws in (a, b):
                msg = ws.receive_json()
                assert set(msg) == {"type", "id", "name", "body", "created_at"}
                assert msg["type"] == "comment"
                assert msg["body"] == "ゴール！！"
                assert msg["name"] == "名無し"


def test_presence_count_increases_and_decreases(client, board_id, redis_db):
    key = f"live-board:board:{board_id}:presence"
    with client.websocket_connect(ws_url(board_id)) as a:
        handshake(a)  # count=1 は handshake 内で受信
        with client.websocket_connect(ws_url(board_id)) as b:
            handshake(b)
            assert a.receive_json() == {"type": "presence", "count": 2}
            assert redis_db.scard(key) == 2
        assert a.receive_json() == {"type": "presence", "count": 1}
        assert redis_db.scard(key) == 1
    wait_scard(redis_db, key, 0)


def test_blank_body_is_rejected(client, board_id, redis_db):
    with client.websocket_connect(ws_url(board_id)) as a:
        handshake(a)
        with client.websocket_connect(ws_url(board_id)) as b:
            handshake(b)
            a.receive_json()  # presence count=2

            post(a, "   ")
            assert a.receive_json() == {"type": "error", "detail": "本文を入力してください"}

            # 空本文が配信されていれば、a・b の次のメッセージはそれになるはず
            post(a, "前半終了")
            assert a.receive_json()["body"] == "前半終了"
            assert b.receive_json()["body"] == "前半終了"

    comments = client.get(f"/api/boards/{board_id}").json()["comments"]
    assert [c["body"] for c in comments] == ["前半終了"]
    assert redis_db.llen(f"live-board:board:{board_id}:recent") == 1


def test_history_is_restored_after_reconnect(client, board_id):
    with client.websocket_connect(ws_url(board_id)) as ws:
        handshake(ws)
        for body in ["先制点", "同点"]:
            post(ws, body)
            ws.receive_json()

    with client.websocket_connect(ws_url(board_id)) as ws:
        assert [c["body"] for c in handshake(ws)] == ["先制点", "同点"]


def test_connect_to_missing_board_is_closed_with_4404(client):
    with client.websocket_connect(ws_url(999)) as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4404


def test_history_keeps_latest_50(client, board_id, redis_db):
    with client.websocket_connect(ws_url(board_id)) as ws:
        handshake(ws)
        for i in range(1, 52):
            post(ws, f"コメント{i}")
            ws.receive_json()

    with client.websocket_connect(ws_url(board_id)) as ws:
        comments = handshake(ws)
    assert [c["body"] for c in comments] == [f"コメント{i}" for i in range(2, 52)]
    assert redis_db.llen(f"live-board:board:{board_id}:recent") == 50


def test_invalid_messages_get_error_and_connection_stays_open(client, board_id):
    with client.websocket_connect(ws_url(board_id)) as ws:
        handshake(ws)
        ws.send_text("これは JSON ではない")
        assert ws.receive_json() == {"type": "error", "detail": "不正なメッセージです"}
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "error", "detail": "不正なメッセージです"}
        ws.send_json({"type": "comment", "name": "A", "body": {"x": 1}})
        assert ws.receive_json() == {"type": "error", "detail": "本文を入力してください"}
        ws.send_json({"type": "comment", "name": ["A"], "body": "ok"})
        assert ws.receive_json() == {"type": "error", "detail": "不正なメッセージです"}
        # 接続は切れていないので、この後の投稿は通る
        post(ws, "まだ繋がっている")
        assert ws.receive_json()["body"] == "まだ繋がっている"


def test_long_name_is_truncated_to_50_chars(client, board_id):
    long_name = "あ" * 60
    with client.websocket_connect(ws_url(board_id)) as ws:
        handshake(ws)
        post(ws, "長い名前の投稿", name=long_name)
        assert ws.receive_json()["name"] == "あ" * 50
    comments = client.get(f"/api/boards/{board_id}").json()["comments"]
    assert comments[0]["name"] == "あ" * 50
