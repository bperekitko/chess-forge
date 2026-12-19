import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from backup_helpers import pre_update_snapshot
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from backend.app import create_app
from backend.core.config import PROJECT_ROOT, resolve_data_directory
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.backup.service import BackupService

ORIGIN = "http://127.0.0.1:8765"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_health_initializes_database(tmp_path: Path) -> None:
    database = tmp_path / "chessforge.sqlite3"
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0026_weakness_refresh",
        )


@pytest.mark.parametrize(
    ("method", "headers", "status"),
    [
        ("GET", {"host": "foreign.example:8765"}, 400),
        ("GET", {"host": "localhost:8765"}, 200),
        ("GET", {"host": "localhost:9999"}, 400),
        ("POST", {"host": "localhost:8765", "origin": "http://localhost:8765"}, 405),
        ("POST", {"host": "localhost:8765", "origin": ORIGIN}, 403),
        ("POST", {"origin": "http://localhost:8765"}, 403),
        ("GET", {"origin": "http://127.0.0.1:9999"}, 403),
        ("GET", {"origin": "null"}, 403),
        ("GET", {"sec-fetch-site": "cross-site"}, 403),
        ("GET", {"sec-fetch-site": "same-site"}, 403),
        ("OPTIONS", {"origin": "https://foreign.example"}, 403),
        ("POST", {}, 403),
        ("POST", {"origin": ORIGIN}, 405),
        ("GET", {"origin": ORIGIN, "sec-fetch-site": "same-origin"}, 200),
    ],
)
@pytest.mark.anyio
async def test_local_request_boundary(
    tmp_path: Path, method: str, headers: dict[str, str], status: int
) -> None:
    app = create_app(tmp_path / "db")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        response = await client.request(method, "/api/health", headers=headers)
        assert response.status_code == status
        assert "access-control-allow-origin" not in response.headers


def test_foreign_keys_and_wal_on_every_connection(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "db")
    try:
        with engine.begin() as writer, engine.connect() as reader:
            for connection in (writer, reader):
                assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "wal"
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            writer.exec_driver_sql("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
            writer.exec_driver_sql("CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))")
            with pytest.raises(IntegrityError):
                writer.exec_driver_sql("INSERT INTO child VALUES (1)")
    finally:
        engine.dispose()


def test_migration_backs_up_existing_wal_data_and_is_idempotent(tmp_path: Path) -> None:
    database = tmp_path / "db"
    engine = create_database_engine(database)
    try:
        backups = BackupService(database)
        with engine.begin() as writer:
            writer.exec_driver_sql("CREATE TABLE example (name TEXT)")
            writer.exec_driver_sql("INSERT INTO example VALUES ('existing')")
        migrate_database(engine, database, before_upgrade=lambda: backups.create("pre-update"))
        migrate_database(engine, database)

        assert set(inspect(engine).get_table_names()) == {
            "alembic_version",
            "example",
            "user_profile",
            "training_availability",
            "settings",
            "campaign",
            "resource",
            "resource_access",
            "training_plan",
            "training_plan_version",
            "training_phase",
            "weekly_plan",
            "daily_mission",
            "exercise_template",
            "scheduled_exercise",
            "plan_import_receipt",
            "training_session",
            "exercise_execution",
            "calendar_mission",
            "calendar_move",
            "session_history_change",
            "game",
            "game_source",
            "chess_com_account",
            "chess_com_archive",
            "chess_com_review",
            "chess_com_suppression",
            "lichess_account",
            "lichess_review",
            "lichess_suppression",
            "game_move",
            "engine_installation",
            "engine_selection",
            "engine_resource_settings",
            "engine_benchmark",
            "analysis_run",
            "analysis_position",
            "analysis_line",
            "analysis_move",
            "analysis_critical",
            "analysis_job",
            "analysis_queue_control",
            "analytics_revision",
            "training_hypothesis",
            "hypothesis_revision",
            "hypothesis_evidence",
            "hypothesis_revision_evidence",
            "hypothesis_alternative",
            "diagnostic_validation",
            "training_intervention",
            "weakness_refresh",
            "training_priority_proposal",
            "active_training_priority",
        }
        snapshot = pre_update_snapshot(tmp_path)
        with closing(sqlite3.connect(snapshot)) as connection:
            assert connection.execute("SELECT name FROM example").fetchone() == ("existing",)
            assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT name FROM example").scalar_one() == "existing"
            assert connection.exec_driver_sql("SELECT * FROM analytics_revision").all() == [("", 0)]
    finally:
        engine.dispose()


def test_data_directory_stays_outside_checkout(tmp_path: Path) -> None:
    assert resolve_data_directory(tmp_path / "external") == tmp_path / "external"
    with pytest.raises(ValueError, match="outside"):
        resolve_data_directory(PROJECT_ROOT / "inside")


def test_clean_initialization_creates_only_approved_tables(tmp_path: Path) -> None:
    database = tmp_path / "db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        assert set(inspect(engine).get_table_names()) == {
            "alembic_version",
            "user_profile",
            "training_availability",
            "settings",
            "campaign",
            "resource",
            "resource_access",
            "training_plan",
            "training_plan_version",
            "training_phase",
            "weekly_plan",
            "daily_mission",
            "exercise_template",
            "scheduled_exercise",
            "plan_import_receipt",
            "training_session",
            "exercise_execution",
            "calendar_mission",
            "calendar_move",
            "session_history_change",
            "game",
            "game_source",
            "chess_com_account",
            "chess_com_archive",
            "chess_com_review",
            "chess_com_suppression",
            "lichess_account",
            "lichess_review",
            "lichess_suppression",
            "game_move",
            "engine_installation",
            "engine_selection",
            "engine_resource_settings",
            "engine_benchmark",
            "analysis_run",
            "analysis_position",
            "analysis_line",
            "analysis_move",
            "analysis_critical",
            "analysis_job",
            "analysis_queue_control",
            "analytics_revision",
            "training_hypothesis",
            "hypothesis_revision",
            "hypothesis_evidence",
            "hypothesis_revision_evidence",
            "hypothesis_alternative",
            "diagnostic_validation",
            "training_intervention",
            "weakness_refresh",
            "training_priority_proposal",
            "active_training_priority",
        }
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT * FROM analytics_revision").all() == [("", 0)]
        assert not (tmp_path / "backups").exists()
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_frontend_fallback_is_limited_to_public_workspace_routes(tmp_path: Path) -> None:
    frontend = tmp_path / "dist"
    assets = frontend / "assets"
    assets.mkdir(parents=True)
    (frontend / "index.html").write_text("<html>ChessForge shell</html>", encoding="utf-8")
    (assets / "app.js").write_text("export {};", encoding="utf-8")
    app = create_app(tmp_path / "db", frontend=frontend)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        for path in (
            "/",
            "/training",
            "/library",
            "/analysis",
            "/analysis/games",
            "/analysis/games/00000000-0000-4000-8000-000000000001?ply=1",
            "/analysis/games/malformed",
            "/settings",
        ):
            response = await client.get(path)
            assert response.status_code == 200
            assert "ChessForge shell" in response.text
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
            assert (await client.head(path)).content == b""

        for path in (
            "/api",
            "/api/missing",
            "/docs",
            "/openapi.json",
            "/assets/missing.js",
            "/analysis/games/00000000-0000-4000-8000-000000000001/missing",
            "/skills",
            "/missing",
            "/index.html",
        ):
            response = await client.get(path)
            assert response.status_code == 404
            assert "ChessForge shell" not in response.text

        assert (await client.get("/api/health")).json() == {"status": "ok"}
        assert (await client.get("/assets/app.js")).text == "export {};"
        assert (
            await client.get("/training", headers={"origin": "http://127.0.0.1:9999"})
        ).status_code == 403
        assert (
            await client.get("/library", headers={"host": "foreign.example:8765"})
        ).status_code == 400
