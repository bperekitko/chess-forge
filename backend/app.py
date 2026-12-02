from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.api.health import health_router
from backend.core.config import DEFAULT_PORT
from backend.core.security import local_requests_only
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database


def create_app(database: Path, port: int = DEFAULT_PORT, frontend: Path | None = None) -> FastAPI:
    engine = create_database_engine(database)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            migrate_database(engine, database)
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="ChessForge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.middleware("http")(local_requests_only(port))
    app.include_router(health_router(engine))
    if frontend is not None:
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app
