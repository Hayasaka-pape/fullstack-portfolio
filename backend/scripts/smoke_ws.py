"""実サーバー＋実 Redis に対する WebSocket スモーク。

使い方: .venv/bin/python scripts/smoke_ws.py http://localhost:8013
"""

import asyncio
import json
import sys
import urllib.request

import websockets

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8013"
WS_BASE = BASE.replace("http", "ws", 1)


def create_board() -> int:
    req = urllib.request.Request(
        f"{BASE}/api/boards",
        data=json.dumps({"title": "スモーク: 日本 vs ブラジル"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as res:
        return json.load(res)["id"]


async def recv(ws, label):
    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
    print(f"  {label} <- {msg}")
    return msg


async def main():
    board_id = create_board()
    url = f"{WS_BASE}/ws/boards/{board_id}"
    print(f"board_id={board_id} url={url}")

    async with websockets.connect(url) as a:
        assert (await recv(a, "A"))["type"] == "history"
        assert await recv(a, "A") == {"type": "presence", "count": 1}
        async with websockets.connect(url) as b:
            assert (await recv(b, "B"))["type"] == "history"
            assert await recv(b, "B") == {"type": "presence", "count": 2}
            assert await recv(a, "A") == {"type": "presence", "count": 2}

            await a.send(json.dumps({"type": "comment", "name": "A", "body": "ゴール！"}))
            from_a, from_b = await recv(a, "A"), await recv(b, "B")
            assert from_a == from_b and from_b["type"] == "comment" and from_b["body"] == "ゴール！"

            await a.send(json.dumps({"type": "comment", "name": "A", "body": "  "}))
            assert await recv(a, "A") == {"type": "error", "detail": "本文を入力してください"}
        assert await recv(a, "A") == {"type": "presence", "count": 1}

    async with websockets.connect(url) as c:
        history = await recv(c, "C")
        assert [m["body"] for m in history["comments"]] == ["ゴール！"]

    async with websockets.connect(f"{WS_BASE}/ws/boards/999999") as d:
        try:
            await d.recv()
            raise AssertionError("存在しないボードで切断されなかった")
        except websockets.ConnectionClosed as e:
            print(f"  D close code={e.rcvd.code}")
            assert e.rcvd.code == 4404

    print("SMOKE OK")


asyncio.run(main())
