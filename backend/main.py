from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import schemas as s
from auth import create_token, current_user, hash_password, verify_password
from models import Base, Comment, Project, ProjectMember, Task, User, engine, get_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="TaskBoard", lifespan=lifespan)
api = APIRouter(prefix="/api")


# ---- permission helpers: non-members always get 404 (existence is hidden) ----

def is_member(db: Session, project_id: int, user_id: int) -> bool:
    return db.get(ProjectMember, (project_id, user_id)) is not None


def get_project(db: Session, project_id: int, user: User) -> Project:
    project = db.get(Project, project_id)
    if project is None or not is_member(db, project_id, user.id):
        raise HTTPException(404, "Project not found")
    return project


def get_task(db: Session, task_id: int, user: User) -> Task:
    task = db.get(Task, task_id)
    if task is None or not is_member(db, task.project_id, user.id):
        raise HTTPException(404, "Task not found")
    return task


def check_assignee(db: Session, project_id: int, assignee_id: int | None) -> None:
    if assignee_id is not None and not is_member(db, project_id, assignee_id):
        raise HTTPException(422, "Assignee must be a project member")


# ---- auth ----

@api.post("/auth/register", response_model=s.UserOut, status_code=201)
def register(body: s.RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "Email already registered")
    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # concurrent registration with the same email
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return user


@api.post("/auth/login", response_model=s.TokenOut)
def login(body: s.LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return s.TokenOut(access_token=create_token(user.id))


# ---- projects ----

@api.get("/projects", response_model=list[s.ProjectOut])
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == user.id)
        .order_by(Project.id)
    )
    return db.scalars(stmt).all()


@api.post("/projects", response_model=s.ProjectOut, status_code=201)
def create_project(body: s.ProjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = Project(name=body.name, description=body.description, owner_id=user.id)
    project.members.append(ProjectMember(user_id=user.id))
    db.add(project)
    db.commit()
    return project


@api.get("/projects/{project_id}", response_model=s.ProjectDetail)
def get_project_detail(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = get_project(db, project_id, user)
    members = [s.UserOut.model_validate(m.user) for m in sorted(project.members, key=lambda m: m.user_id)]
    return s.ProjectDetail(**s.ProjectOut.model_validate(project).model_dump(), members=members)


@api.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    project = get_project(db, project_id, user)
    if project.owner_id != user.id:
        raise HTTPException(403, "Only the owner can delete the project")
    db.delete(project)
    db.commit()
    return Response(status_code=204)


@api.post("/projects/{project_id}/members", response_model=s.UserOut, status_code=201)
def add_member(
    project_id: int, body: s.MemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    project = get_project(db, project_id, user)
    if project.owner_id != user.id:
        raise HTTPException(403, "Only the owner can add members")
    target = db.scalar(select(User).where(User.email == body.email))
    if target is None:
        raise HTTPException(404, "User not found")
    if is_member(db, project_id, target.id):
        raise HTTPException(409, "User is already a member")
    db.add(ProjectMember(project_id=project_id, user_id=target.id))
    db.commit()
    return target


# ---- tasks ----

@api.get("/projects/{project_id}/tasks", response_model=s.TaskPage)
def list_tasks(
    project_id: int,
    status: s.Status | None = None,
    assignee_id: int | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    get_project(db, project_id, user)
    stmt = select(Task).where(Task.project_id == project_id)
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if assignee_id is not None:
        stmt = stmt.where(Task.assignee_id == assignee_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Task.id).limit(limit).offset(offset)).all()
    return s.TaskPage(items=[s.TaskOut.model_validate(t) for t in items], total=total)


@api.post("/projects/{project_id}/tasks", response_model=s.TaskOut, status_code=201)
def create_task(
    project_id: int, body: s.TaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    get_project(db, project_id, user)
    check_assignee(db, project_id, body.assignee_id)
    task = Task(project_id=project_id, created_by=user.id, **body.model_dump())
    db.add(task)
    db.commit()
    return task


@api.get("/tasks/{task_id}", response_model=s.TaskOut)
def get_task_detail(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_task(db, task_id, user)


@api.patch("/tasks/{task_id}", response_model=s.TaskOut)
def update_task(
    task_id: int, body: s.TaskUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    task = get_task(db, task_id, user)
    data = body.model_dump(exclude_unset=True)
    for field in ("title", "description", "status", "priority"):
        if field in data and data[field] is None:
            raise HTTPException(422, f"{field} cannot be null")
    if "assignee_id" in data:
        check_assignee(db, task.project_id, data["assignee_id"])
    for field, value in data.items():
        setattr(task, field, value)
    db.commit()
    return task


@api.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(get_task(db, task_id, user))
    db.commit()
    return Response(status_code=204)


# ---- comments ----

@api.get("/tasks/{task_id}/comments", response_model=list[s.CommentOut])
def list_comments(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_task(db, task_id, user)
    return db.scalars(select(Comment).where(Comment.task_id == task_id).order_by(Comment.id)).all()


@api.post("/tasks/{task_id}/comments", response_model=s.CommentOut, status_code=201)
def create_comment(
    task_id: int, body: s.CommentIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    get_task(db, task_id, user)
    comment = Comment(task_id=task_id, author_id=user.id, body=body.body)
    db.add(comment)
    db.commit()
    return comment


app.include_router(api)
