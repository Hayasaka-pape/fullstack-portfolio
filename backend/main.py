"""Readlist API（FastAPI + pymongo）。全エンドポイントをこの1ファイルに置く。"""
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from urllib.parse import urlparse

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, Field
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.environ.get("MONGO_DB", "readlist")
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-secret-change-me")
TOKEN_TTL = timedelta(hours=24)
PBKDF2_ITERATIONS = 600_000  # OWASP 推奨値（PBKDF2-HMAC-SHA256）。テストでは下げる

app = FastAPI(title="Readlist")


# ---- DB ----
_db = None


def ensure_indexes(db):
    db.users.create_index("email", unique=True)
    db.items.create_index([("user_id", ASCENDING), ("url", ASCENDING)], unique=True)


def get_db():
    """初回呼び出し時に MongoClient を作る。テストでは dependency_overrides で mongomock に差し替える。"""
    global _db
    if _db is None:
        _db = MongoClient(MONGO_URL)[MONGO_DB]
        ensure_indexes(_db)
    return _db


Db = Annotated[Database, Depends(get_db)]


# ---- 認証 ----
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, dk = stored.split("$")
    calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(calc.hex(), dk)


bearer = HTTPBearer(auto_error=False)


def current_user_id(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> ObjectId:
    unauthorized = HTTPException(401, "認証が必要です", headers={"WWW-Authenticate": "Bearer"})
    if cred is None:
        raise unauthorized
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
        return ObjectId(payload["sub"])
    except (jwt.PyJWTError, KeyError, InvalidId, TypeError):
        raise unauthorized


UserId = Annotated[ObjectId, Depends(current_user_id)]


# ---- スキーマ ----
def check_url(v: str) -> str:
    p = urlparse(v)
    if p.scheme not in ("http", "https") or not p.netloc or any(c.isspace() for c in v):
        raise ValueError("URL は http:// または https:// で始まる形式で入力してください")
    return v


def clean_tags(tags: list[str]) -> list[str]:
    return list(dict.fromkeys(t.strip() for t in tags if t.strip()))


Url = Annotated[str, Field(max_length=2048), AfterValidator(check_url)]
Title = Annotated[str, Field(min_length=1, max_length=200)]
Tags = Annotated[list[str], AfterValidator(clean_tags)]


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=254)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class ItemIn(BaseModel):
    url: Url
    title: Title
    note: str = ""
    tags: Tags = []


class ItemPatch(BaseModel):
    url: Url | None = None
    title: Title | None = None
    note: str | None = None
    tags: Tags | None = None
    is_read: bool | None = None


def now() -> datetime:
    """BSON の日時はミリ秒精度なので保存前に揃える（作成時の応答と再取得値を一致させるため）。"""
    t = datetime.now(timezone.utc)
    return t.replace(microsecond=t.microsecond // 1000 * 1000)


def to_item(d: dict) -> dict:
    created = d["created_at"]
    if created.tzinfo is None:  # pymongo は既定で naive(UTC) を返す
        created = created.replace(tzinfo=timezone.utc)
    return {
        "id": str(d["_id"]),
        "url": d["url"],
        "title": d["title"],
        "note": d["note"],
        "tags": d["tags"],
        "is_read": d["is_read"],
        "created_at": created,
    }


def not_found():
    return HTTPException(404, "アイテムが見つかりません")


def duplicate_url():
    return HTTPException(409, "この URL は既に保存されています")


def own_filter(item_id: str, uid: ObjectId) -> dict:
    """本人のアイテムに限定するフィルタ。他人のもの・不正な ID はすべて 404 にする。"""
    if not ObjectId.is_valid(item_id):
        raise not_found()
    return {"_id": ObjectId(item_id), "user_id": uid}


# ---- エンドポイント ----
@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn, db: Db):
    doc = {
        "email": body.email.lower(),
        "name": body.name,
        "password_hash": hash_password(body.password),
        "created_at": now(),
    }
    try:
        result = db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "このメールアドレスは登録済みです")
    return {"id": str(result.inserted_id), "email": doc["email"], "name": doc["name"]}


@app.post("/api/auth/login")
def login(body: LoginIn, db: Db):
    user = db.users.find_one({"email": body.email.lower()})
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "メールアドレスまたはパスワードが違います")
    exp = datetime.now(timezone.utc) + TOKEN_TTL
    token = jwt.encode({"sub": str(user["_id"]), "exp": exp}, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "token_type": "bearer"}


@app.get("/api/items")
def list_items(db: Db, uid: UserId, tag: str | None = None, q: str | None = None, unread: bool = False):
    query: dict = {"user_id": uid}
    if tag:
        query["tags"] = tag
    if q:
        pattern = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"title": pattern}, {"note": pattern}]
    if unread:
        query["is_read"] = False
    cursor = db.items.find(query).sort([("created_at", DESCENDING), ("_id", DESCENDING)])
    return [to_item(d) for d in cursor]


@app.post("/api/items", status_code=201)
def create_item(body: ItemIn, db: Db, uid: UserId):
    doc = {"user_id": uid, **body.model_dump(), "is_read": False, "created_at": now()}
    try:
        db.items.insert_one(doc)
    except DuplicateKeyError:
        raise duplicate_url()
    return to_item(doc)


@app.get("/api/items/{item_id}")
def get_item(item_id: str, db: Db, uid: UserId):
    doc = db.items.find_one(own_filter(item_id, uid))
    if doc is None:
        raise not_found()
    return to_item(doc)


@app.patch("/api/items/{item_id}")
def update_item(item_id: str, body: ItemPatch, db: Db, uid: UserId):
    flt = own_filter(item_id, uid)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    try:
        if changes:
            doc = db.items.find_one_and_update(flt, {"$set": changes}, return_document=ReturnDocument.AFTER)
        else:
            doc = db.items.find_one(flt)
    except DuplicateKeyError:
        raise duplicate_url()
    if doc is None:
        raise not_found()
    return to_item(doc)


@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: str, db: Db, uid: UserId):
    if db.items.delete_one(own_filter(item_id, uid)).deleted_count == 0:
        raise not_found()
    return Response(status_code=204)
