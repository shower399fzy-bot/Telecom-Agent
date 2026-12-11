from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from starlette.routing import Route

from app.operator.api import register
from app.operator.db.database import engine, initialize_mock_db
from app.operator.mcp_server import create_mcp_app


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    try:
        await initialize_mock_db()
        async with mcp_app.lifespan(mcp_app):
            yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)
register(app)
@app.get("/health")
def health():
    return {"status": "ok"}


mcp_app = create_mcp_app(app)
app.router.routes.append(Route("/mcp", endpoint=mcp_app, name="operator-mcp"))


def main() -> None:
    uvicorn.run("app.operator.main:app", host="127.0.0.1", port=3000,reload=True)
