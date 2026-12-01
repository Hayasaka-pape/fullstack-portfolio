import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from app.db import Base, SessionLocal, engine, get_db
from app.models import Board, Comment
from app.schemas import BoardCreate, BoardDetail, BoardOut, CommentOut

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
HISTORY_LIMIT = 50
WS_NOT_FOUND = 4404

logger = logging.getLogger("live_board")

# shield で切り離した後片付けタスクの参照保持用。参照が無いと実行中に
# GC されうる（asyncio の注意書き）。完了時に discard する。
_background_tasks: set[asyncio.Task] = set()


def create_redis() -> Redis:
    return Redis.from_url(REDIS_URL, decode_responses=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    app.state.redis = create_redis()
    try:
        await app.state.redis.ping()
    except RedisError:
        logger.exception("Redis に接続できません（%s）", REDIS_URL)
    yield
    await app.state.redis.aclose()


app = FastAPI(title="Live Board", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5183"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_redis(conn: HTTPConnection) -> Redis:
    return conn.app.state.redis


def comments_channel(board_id: int) -> str:
    return f"live-board:board:{board_id}:comments"


def presence_key(board_id: int) -> str:
    return f"live-board:board:{board_id}:presence"


def recent_key(board_id: int) -> str:
    return f"live-board:board:{board_id}:recent"


def recent_comments(db: Session, board_id: int) -> list[CommentOut]:
    rows = db.scalars(
        select(Comment)
        .where(Comment.board_id == board_id)
        .order_by(Comment.id.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    return [CommentOut.model_validate(c) for c in reversed(rows)]


@app.get("/api/boards", response_model=list[BoardOut])
def list_boards(db: Session = Depends(get_db)):
    return db.scalars(select(Board).order_by(Board.id.desc())).all()


@app.post("/api/boards", response_model=BoardOut, status_code=201)
def create_board(data: BoardCreate, db: Session = Depends(get_db)):
    board = Board(title=data.title, memo=data.memo)
    db.add(board)
    db.commit()
    db.refresh(board)
    return board


@app.get("/api/boards/{board_id}", response_model=BoardDetail)
def get_board(board_id: int, db: Session = Depends(get_db)):
    board = db.get(Board, board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="ボードが見つかりません")
    return BoardDetail(
        **BoardOut.model_validate(board).model_dump(),
        comments=recent_comments(db, board_id),
    )


async def publish_presence(redis: Redis, board_id: int) -> None:
    count = await redis.scard(presence_key(board_id))
    await redis.publish(comments_channel(board_id), json.dumps({"type": "presence", "count": count}))


async def relay(pubsub: PubSub, websocket: WebSocket, stop: asyncio.Event) -> None:
    # listen() はブロッキング読み取りのため、切断時にタスクのキャンセルが
    # 届かず aclose() とデッドロックすることがある（redis-py 8.2 + TestClient
    # で確認）。get_message(timeout=...) のポーリングにし、stop で抜ける。
    while not stop.is_set():
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
        if message is not None and message["type"] == "message":
            await websocket.send_text(message["data"])


async def save_and_publish(redis: Redis, board_id: int, name: str, body: str) -> None:
    with SessionLocal() as db:
        comment = Comment(board_id=board_id, name=name, body=body)
        db.add(comment)
        db.commit()
        db.refresh(comment)
        payload = {"type": "comment", **CommentOut.model_validate(comment).model_dump(mode="json")}
    text = json.dumps(payload, ensure_ascii=False)
    async with redis.pipeline(transaction=True) as pipe:
        pipe.lpush(recent_key(board_id), text)
        pipe.ltrim(recent_key(board_id), 0, HISTORY_LIMIT - 1)
        pipe.publish(comments_channel(board_id), text)
        await pipe.execute()


@app.websocket("/ws/boards/{board_id}")
async def board_ws(websocket: WebSocket, board_id: int, redis: Redis = Depends(get_redis)):
    # accept してから close しないと、実サーバー（uvicorn）では close code が届かず HTTP 403 になる
    await websocket.accept()
    conn_id = uuid.uuid4().hex
    pubsub = redis.pubsub()
    stop = asyncio.Event()
    relay_task: asyncio.Task | None = None

    async def _cleanup() -> None:
        # 接続開始処理の途中で切れた場合でも安全に動くこと。
        # srem・人数通知の失敗があっても購読のクローズまで到達させる。
        if relay_task is not None:
            try:
                await asyncio.wait_for(
                    asyncio.gather(relay_task, return_exceptions=True), timeout=2
                )
            except asyncio.TimeoutError:
                relay_task.cancel()
        try:
            await redis.srem(presence_key(board_id), conn_id)
            await publish_presence(redis, board_id)
        except RedisError:
            logger.exception("presence の後片付けに失敗しました（board_id=%s）", board_id)
        # コルーチンはループ内で遅延生成する。タプルで先に作ると、
        # 途中でキャンセルされたときに aclose() が未 await のまま残り
        # RuntimeWarning になる。
        for closer in (pubsub.unsubscribe, pubsub.aclose):
            try:
                await asyncio.wait_for(closer(), timeout=2)
            except Exception:
                logger.exception("pubsub のクローズに失敗しました（board_id=%s）", board_id)

    try:
        with SessionLocal() as db:
            if db.get(Board, board_id) is None:
                await websocket.close(code=WS_NOT_FOUND)
                return
        # 履歴を読むより先に subscribe する。逆の順序だと、その間に届いた
        # 投稿が history にも購読にも入らず取りこぼす。重複は
        # クライアントがコメント id で除く（BoardView.tsx）。
        await pubsub.subscribe(comments_channel(board_id))
        with SessionLocal() as db:
            history = recent_comments(db, board_id)
        await websocket.send_json(
            {"type": "history", "comments": [c.model_dump(mode="json") for c in history]}
        )
        await redis.sadd(presence_key(board_id), conn_id)
        await publish_presence(redis, board_id)
        relay_task = asyncio.create_task(relay(pubsub, websocket, stop))
        while True:
            try:
                data = json.loads(await websocket.receive_text())
            except json.JSONDecodeError:
                data = None
            if not isinstance(data, dict) or data.get("type") != "comment":
                await websocket.send_json({"type": "error", "detail": "不正なメッセージです"})
                continue
            body = data.get("body")
            if not isinstance(body, str) or not body.strip():
                await websocket.send_json({"type": "error", "detail": "本文を入力してください"})
                continue
            name = data.get("name")
            if not isinstance(name, str):
                await websocket.send_json({"type": "error", "detail": "不正なメッセージです"})
                continue
            await save_and_publish(redis, board_id, name.strip()[:50] or "名無し", body.strip())
    except WebSocketDisconnect:
        pass
    finally:
        # 後片付けは shield で守る。TestClient は close 送信直後にスコープを
        # キャンセルするため、素の await では srem の前に中断され人数が
        # 残る。実サーバーでは通常終了するが、同じ順序で安全側に倒す。
        # 先に relay を止め、srem + 人数通知を済ませてから購読を閉じる。
        # CancelledError を握りつぶすのは、TestClient の __exit__ から
        # 伝播させないため（後片付け自体は shield 内で完了している）。
        stop.set()
        cleanup_task = asyncio.ensure_future(_cleanup())
        _background_tasks.add(cleanup_task)
        cleanup_task.add_done_callback(_background_tasks.discard)
        try:
            await asyncio.shield(cleanup_task)
        except asyncio.CancelledError:
            pass
