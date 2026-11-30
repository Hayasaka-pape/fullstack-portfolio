from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from auth import create_token, current_user, hash_password, optional_user, verify_password
from db import Base, Post, Tag, User, engine, get_db, now


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Blog API", lifespan=lifespan)

# ---- スキーマ ----

Status = Literal["draft", "published"]
# SQLite は tz を保存しないため、UTC として読み戻す
UTCDatetime = Annotated[datetime, AfterValidator(lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc))]
TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Title = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    created_at: UTCDatetime


class PostIn(BaseModel):
    title: Title
    body: str
    status: Status = "draft"
    tags: list[TagName] = []


class PostPatch(BaseModel):
    title: Title | None = None
    body: str | None = None
    status: Status | None = None
    tags: list[TagName] | None = None


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    body: str
    status: Status
    published_at: UTCDatetime | None
    created_at: UTCDatetime
    updated_at: UTCDatetime
    author: UserOut
    tags: list[str]

    @field_validator("tags", mode="before")
    @classmethod
    def tag_names(cls, v):
        return [t.name for t in v]


class AuthorOut(UserOut):
    posts: list[PostOut]


# ---- ヘルパー ----


def with_relations(stmt):
    """一覧・詳細では著者とタグを eager load して N+1 を防ぐ。"""
    return stmt.options(joinedload(Post.author), selectinload(Post.tags))


def resolve_tags(db: Session, names: list[str]) -> list[Tag]:
    """タグ名 → Tag。既存は再利用し、なければ作成する（重複は除去）。"""
    names = list(dict.fromkeys(names))
    if not names:
        return []
    existing = {t.name: t for t in db.scalars(select(Tag).where(Tag.name.in_(names)))}
    return [existing.get(n) or Tag(name=n) for n in names]


def set_status(post: Post, status: str) -> None:
    """状態遷移。公開時に published_at を記録し、下書きに戻したら null に戻す。"""
    if post.status == status:
        return
    post.status = status
    post.published_at = now() if status == "published" else None


def get_own_post(db: Session, post_id: int, user: User) -> Post:
    post = db.get(Post, post_id)
    # 他人の下書きは存在自体を隠す
    if post is None or (post.author_id != user.id and post.status == "draft"):
        raise HTTPException(404, "記事が見つかりません")
    if post.author_id != user.id:
        raise HTTPException(403, "他人の記事は編集・削除できません")
    return post


# ---- 認証 ----


@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(409, "このメールアドレスは登録済みです")
    user = User(email=data.email, name=data.name, password_hash=hash_password(data.password))
    db.add(user)
    db.commit()
    return user


@app.post("/api/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "メールアドレスまたはパスワードが違います")
    return TokenOut(access_token=create_token(user.id))


# ---- 記事 ----


@app.get("/api/posts", response_model=list[PostOut])
def list_posts(
    q: str | None = None,
    tag: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = with_relations(select(Post)).where(Post.status == "published")
    if q:
        stmt = stmt.where(or_(Post.title.contains(q, autoescape=True), Post.body.contains(q, autoescape=True)))
    if tag:
        stmt = stmt.where(Post.tags.any(Tag.name == tag))
    stmt = stmt.order_by(Post.published_at.desc(), Post.id.desc()).limit(limit).offset(offset)
    return db.scalars(stmt).all()


# /api/posts/{id} より先に定義する（"mine" が id として解釈されないように）
@app.get("/api/posts/mine", response_model=list[PostOut])
def my_posts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = with_relations(select(Post)).where(Post.author_id == user.id)
    return db.scalars(stmt.order_by(Post.updated_at.desc(), Post.id.desc())).all()


@app.get("/api/posts/{post_id}", response_model=PostOut)
def get_post(post_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    post = db.scalar(with_relations(select(Post)).where(Post.id == post_id))
    if post is None or (post.status == "draft" and (user is None or user.id != post.author_id)):
        raise HTTPException(404, "記事が見つかりません")
    return post


@app.post("/api/posts", response_model=PostOut, status_code=201)
def create_post(data: PostIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    post = Post(author=user, title=data.title, body=data.body, tags=resolve_tags(db, data.tags))
    set_status(post, data.status)
    db.add(post)
    db.commit()
    return post


@app.patch("/api/posts/{post_id}", response_model=PostOut)
def update_post(post_id: int, data: PostPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    post = get_own_post(db, post_id, user)
    if data.title is not None:
        post.title = data.title
    if data.body is not None:
        post.body = data.body
    if data.tags is not None:
        post.tags = resolve_tags(db, data.tags)
    if data.status is not None:
        set_status(post, data.status)
    post.updated_at = now()  # タグだけの変更でも更新日時を進める
    db.commit()
    return post


@app.delete("/api/posts/{post_id}", status_code=204)
def delete_post(post_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(get_own_post(db, post_id, user))
    db.commit()
    return Response(status_code=204)


# ---- 著者 ----


@app.get("/api/authors/{author_id}", response_model=AuthorOut)
def get_author(author_id: int, db: Session = Depends(get_db)):
    user = db.get(User, author_id)
    if user is None:
        raise HTTPException(404, "著者が見つかりません")
    stmt = with_relations(select(Post)).where(Post.author_id == author_id, Post.status == "published")
    posts = db.scalars(stmt.order_by(Post.published_at.desc(), Post.id.desc())).all()
    return {"id": user.id, "name": user.name, "created_at": user.created_at, "posts": posts}
