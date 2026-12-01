from contextlib import asynccontextmanager

from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter

from app.db import Base, SessionLocal, engine
from app.schema import schema


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


def get_context():
    with SessionLocal() as db:
        yield {"db": db}


app = FastAPI(title="Recipe GraphQL API", lifespan=lifespan)
app.include_router(GraphQLRouter(schema, context_getter=get_context), prefix="/graphql")
