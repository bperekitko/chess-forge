import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from backend.api.calendar import calendar_router
from backend.api.health import health_router
from backend.api.library import library_router
from backend.api.plan_transfer import plan_transfer_router
from backend.api.planner import planner_router
from backend.api.profile import configuration_router
from backend.api.session import session_router
from backend.core.config import DEFAULT_PORT
from backend.core.security import local_requests_only
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.library.store import ResourceStore
from backend.modules.planner.service import TrainingPlanner
from backend.modules.planner.transfer import PlanTransfer
from backend.modules.profile.store import ProfileStore
from backend.modules.session.service import TrainingSessions

logger = logging.getLogger(__name__)


async def checkpoint_sessions(sessions: TrainingSessions) -> None:
    while True:
        await asyncio.sleep(1)
        try:
            await asyncio.to_thread(sessions.checkpoint)
        except SQLAlchemyError:
            logger.exception("Could not save the training timer checkpoint")


def create_app(database: Path, port: int = DEFAULT_PORT, frontend: Path | None = None) -> FastAPI:
    engine = create_database_engine(database)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            migrate_database(engine, database)
            app.state.profile_store = ProfileStore(engine)
            app.state.resource_store = ResourceStore(engine)
            app.state.resource_store.seed()
            app.state.training_planner = TrainingPlanner(
                engine, app.state.profile_store, app.state.resource_store
            )
            app.state.training_planner.seed()
            app.state.plan_transfer = PlanTransfer(app.state.training_planner)
            sessions = TrainingSessions(app.state.training_planner)
            sessions.recover()
            app.state.training_sessions = sessions
            checkpoint = asyncio.create_task(checkpoint_sessions(sessions))
            try:
                yield
            finally:
                checkpoint.cancel()
                with suppress(asyncio.CancelledError):
                    await checkpoint
                sessions.checkpoint(pause=True)
        finally:
            engine.dispose()

    app = FastAPI(
        title="ChessForge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.middleware("http")(local_requests_only(port))
    app.include_router(health_router(engine))
    app.include_router(configuration_router())
    app.include_router(library_router())
    app.include_router(planner_router())
    app.include_router(session_router())
    app.include_router(calendar_router())
    app.include_router(plan_transfer_router())
    if frontend is not None:

        async def app_shell() -> FileResponse:
            return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

        # A frontend route must be explicit. Other paths keep their normal HTTP responses.
        for path in ("/", "/training", "/calendar", "/library", "/settings"):
            app.add_api_route(path, app_shell, methods=["GET", "HEAD"], include_in_schema=False)
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")
    return app
