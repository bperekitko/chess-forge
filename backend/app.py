import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from anyio import to_thread
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.api.analysis_evidence import analysis_evidence_router
from backend.api.analysis_queue import analysis_queue_router
from backend.api.backup import backup_router
from backend.api.calendar import calendar_router
from backend.api.chess_com import chess_com_router
from backend.api.engines import engine_router
from backend.api.game_sources import game_sources_router
from backend.api.health import health_router
from backend.api.library import library_router
from backend.api.lichess import lichess_router
from backend.api.performance import performance_router
from backend.api.pgn_import import pgn_import_router
from backend.api.plan_transfer import plan_transfer_router
from backend.api.planner import planner_router
from backend.api.profile import configuration_router
from backend.api.session import session_router
from backend.api.weaknesses import weaknesses_router
from backend.core.config import DEFAULT_PORT
from backend.core.restore_gate import RestoreGate, RestoreMiddleware
from backend.core.security import local_requests_only
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.analysis.critical import CriticalExecutor
from backend.modules.analysis.queue import Queue
from backend.modules.analysis.store import AnalysisStore
from backend.modules.analysis.worker import Executor, Worker
from backend.modules.backup.archive import APP_VERSION
from backend.modules.backup.service import ERRORS, BackupService
from backend.modules.calendar.service import TrainingCalendar
from backend.modules.engines.releases import Releases
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore
from backend.modules.games.chess_com.client import ChessComClient
from backend.modules.games.chess_com.repository import Repository as ChessComRepository
from backend.modules.games.chess_com.service import ChessCom
from backend.modules.games.lichess.client import LichessClient
from backend.modules.games.lichess.repository import Repository as LichessRepository
from backend.modules.games.lichess.service import Lichess
from backend.modules.games.pgn_import import PGNImport
from backend.modules.games.store import GameStore
from backend.modules.library.store import ResourceStore
from backend.modules.performance.cache import PerformanceCache
from backend.modules.planner.service import TrainingPlanner
from backend.modules.planner.transfer import PlanTransfer
from backend.modules.profile.store import ProfileStore
from backend.modules.session.service import TrainingSessions
from backend.modules.weakness.priorities import PriorityStore
from backend.modules.weakness.refresh import EvidenceRefresh, RefreshConflict

logger = logging.getLogger(__name__)


def initialize(
    engine: Engine,
) -> tuple[ProfileStore, ResourceStore, TrainingPlanner, TrainingSessions]:
    profiles = ProfileStore(engine)
    resources = ResourceStore(engine)
    resources.seed()
    planner = TrainingPlanner(engine, profiles, resources)
    planner.seed()
    sessions = TrainingSessions(planner)
    sessions.recover()
    return profiles, resources, planner, sessions


async def maintenance(
    stop: asyncio.Event,
    gate: RestoreGate,
    sessions: TrainingSessions,
    backups: BackupService,
) -> None:
    loop = asyncio.get_running_loop()
    next_backup = loop.time() + 60
    task: asyncio.Task[None] | None = None
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=1)
            break
        except TimeoutError:
            pass
        async with gate.enter() as granted:
            if not granted:
                continue
            try:
                await to_thread.run_sync(sessions.checkpoint)
            except SQLAlchemyError:
                logger.exception("Could not save the training timer checkpoint")
            if loop.time() >= next_backup:
                # A separate task lets the one-second timer checkpoint continue during backup.
                next_backup = loop.time() + 60
                if task is None or task.done():
                    task = asyncio.create_task(run_backup_check(gate, backups))
    if task is not None:
        await task


async def run_backup_check(gate: RestoreGate, backups: BackupService) -> None:
    async with gate.enter() as granted:
        if granted:
            try:
                await to_thread.run_sync(backups.scheduled)
            except ERRORS:
                logger.exception("Could not check scheduled backups")


async def refresh_weakness_evidence(
    stop: asyncio.Event, gate: RestoreGate, refresh: EvidenceRefresh
) -> None:
    while not stop.is_set():
        async with gate.enter() as granted:
            if granted:
                try:
                    await to_thread.run_sync(refresh.refresh)
                except RefreshConflict:
                    # An analysis/input transaction won the race. Retry against its committed data.
                    pass
                except (SQLAlchemyError, ValueError, *ERRORS):
                    logger.exception("Could not refresh weakness evidence")
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            pass


def create_app(
    database: Path,
    port: int = DEFAULT_PORT,
    frontend: Path | None = None,
    *,
    analysis_executor: Executor | Literal["standard"] | None = "standard",
) -> FastAPI:
    engine = create_database_engine(database)
    gate = RestoreGate()
    performance_cache = PerformanceCache(database)
    weakness_refresh = EvidenceRefresh(engine, database)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        backups = BackupService(database)
        app.state.backups = backups
        try:
            if (
                database.is_file()
                and backups.preferences.installed_version is not None
                and backups.preferences.installed_version != APP_VERSION
            ):
                backups.create("pre-update")
                migrate_database(engine, database, protect=False)
            else:
                migrate_database(
                    engine, database, before_upgrade=lambda: backups.create("pre-update")
                )
            profiles, resources, planner, sessions = initialize(engine)
            app.state.profile_store = profiles
            app.state.resource_store = resources
            app.state.training_planner = planner
            app.state.plan_transfer = PlanTransfer(
                planner, TrainingCalendar(sessions), performance_cache
            )
            games = GameStore(engine)
            app.state.analysis_store = AnalysisStore(games, gate)
            app.state.game_sources_revision = uuid4()
            app.state.pgn_import = PGNImport(games, profiles)
            engines = Engines(EngineStore(engine), database.parent, gate, Releases())
            app.state.engines = engines
            queue = Queue(app.state.analysis_store)
            queue.recover()
            executor = (
                CriticalExecutor(queue.store)
                if analysis_executor == "standard"
                else analysis_executor
            )
            worker = Worker(queue, engines, executor)
            app.state.analysis_worker = worker
            chess_com = ChessCom(ChessComRepository(games, profiles), ChessComClient(), gate)
            app.state.chess_com = chess_com
            lichess = Lichess(LichessRepository(games, profiles), LichessClient(), gate)
            app.state.lichess = lichess
            app.state.training_sessions = sessions
            app.state.weakness_refresh = weakness_refresh
            app.state.priority_store = PriorityStore(engine)
            backups.installed()
            stop = asyncio.Event()
            periodic = asyncio.create_task(maintenance(stop, gate, sessions, backups))
            startup = asyncio.create_task(run_backup_check(gate, backups))
            game_sync = asyncio.gather(chess_com.serve(stop), lichess.serve(stop))
            analysis_task = asyncio.create_task(worker.serve())
            weakness_task = asyncio.create_task(
                refresh_weakness_evidence(stop, gate, weakness_refresh)
            )
            try:
                yield
            finally:
                stop.set()
                analysis_task.cancel()
                await asyncio.gather(analysis_task, return_exceptions=True)
                await engines.close()
                await periodic
                await startup
                await game_sync
                await weakness_task
                sessions.checkpoint(pause=True)
        finally:
            performance_cache.close()
            backups.close()
            engine.dispose()

    app = FastAPI(
        title="ChessForge",
        version=APP_VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(RestoreMiddleware, gate=gate)
    app.middleware("http")(local_requests_only(port))
    app.include_router(health_router(engine))

    def after_restore() -> None:
        performance_cache.reset()
        weakness_refresh.last_revision = None
        app.state.game_sources_revision = uuid4()
        app.state.pgn_import.clear()
        app.state.chess_com.invalidate()
        app.state.lichess.invalidate()
        app.state.engines.invalidate()
        app.state.analysis_worker.queue.recover()

    async def stop_engine() -> None:
        # Release the persistent revision reader before replacing the SQLite file.
        performance_cache.reset()
        await app.state.engines.analysis.close()

    app.include_router(backup_router(engine, initialize, after_restore, stop_engine))
    app.include_router(chess_com_router())
    app.include_router(lichess_router())
    app.include_router(configuration_router())
    app.include_router(library_router())
    app.include_router(planner_router())
    app.include_router(session_router())
    app.include_router(calendar_router())
    app.include_router(plan_transfer_router())
    app.include_router(pgn_import_router())
    app.include_router(game_sources_router())
    app.include_router(engine_router())
    app.include_router(analysis_queue_router())
    app.include_router(analysis_evidence_router())
    app.include_router(performance_router(database, performance_cache))
    app.include_router(weaknesses_router(engine, weakness_refresh))
    if frontend is not None:

        async def app_shell() -> FileResponse:
            return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

        # A frontend route must be explicit. Other paths keep their normal HTTP responses.
        for path in (
            "/",
            "/training",
            "/calendar",
            "/library",
            "/analysis",
            "/analysis/performance",
            "/analysis/weaknesses",
            "/analysis/games",
            "/analysis/games/{game_id}",
            "/settings",
        ):
            app.add_api_route(path, app_shell, methods=["GET", "HEAD"], include_in_schema=False)
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")
    return app
