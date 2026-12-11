from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import register
from app.db.database import engine, initialize_mock_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    try:
        await initialize_mock_db()
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)
register(app)


@app.get("/health")
def health():
    return {"status": "ok"}


def main() -> None:
    uvicorn.run("app.main:app", host="127.0.0.1", port=3001,reload=True)
