from fastapi import FastAPI

from app.operator.api.accounts import router as accounts_router
from app.operator.api.lines import router as lines_router
from app.operator.api.operations import router as operations_router
from app.operator.api.orders import router as orders_router
from app.operator.api.packages import router as packages_router


def register(app: FastAPI) -> None:
    app.include_router(accounts_router)
    app.include_router(lines_router)
    app.include_router(operations_router)
    app.include_router(orders_router)
    app.include_router(packages_router)
