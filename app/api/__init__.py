from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import agent, approvals, auth, conversations, evidence, messages, operations, tickets
from app.services.base import RecordNotFoundError, StateConflictError


def register(app: FastAPI) -> None:
    @app.exception_handler(RecordNotFoundError)
    async def record_not_found(request: Request, error: RecordNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(StateConflictError)
    async def state_conflict(request: Request, error: StateConflictError):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    for router in (conversations.router, tickets.router, messages.router, evidence.router, approvals.router, operations.router):
        app.include_router(router)
    app.include_router(auth.router)
    app.include_router(agent.router)
