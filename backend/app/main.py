from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import Base, engine
from app.routers import auth, subscriptions


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Subscriptions", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(subscriptions.router)
