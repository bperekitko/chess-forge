import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from backup_helpers import pre_update_snapshot
from httpx import ASGITransport, AsyncClient

from backend.app import create_app
from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine

ORIGIN = "http://127.0.0.1:8765"
HEADERS = {"Origin": ORIGIN}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def payload() -> dict[str, object]:
    return {
        "profile": {"display_name": "Test Player"},
        "schedule": {"days": ["saturday", "wednesday"], "session_minutes": 41},
    }


@asynccontextmanager
async def run_app(database: Path) -> AsyncIterator[AsyncClient]:
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        yield client


@pytest.mark.anyio
async def test_onboarding_persists_and_duplicate_requests_are_safe(tmp_path: Path) -> None:
    database = tmp_path / "test.sqlite3"
    async with run_app(database) as client:
        assert (await client.get("/api/configuration")).json() == {"configuration": None}
        assert (await client.post("/api/configuration", json=payload())).status_code == 403
        created = await client.post("/api/configuration", json=payload(), headers=HEADERS)
        assert created.status_code == 200
        saved = created.json()
        assert saved == {
            "profile": {"display_name": "Test Player", "chess_com_username": None, "rating": None},
            "schedule": {"days": ["wednesday", "saturday"], "session_minutes": 41},
            "campaign": None,
            "revision": 1,
        }
        assert (
            await client.post("/api/configuration", json=payload(), headers=HEADERS)
        ).json() == saved
        different = payload() | {"profile": {"display_name": "Different"}}
        assert (
            await client.post("/api/configuration", json=different, headers=HEADERS)
        ).status_code == 409

    async with run_app(database) as restarted:
        assert (await restarted.get("/api/configuration")).json() == {"configuration": saved}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("profile", {"display_name": " ", "rating": 100}),
        ("profile", {"display_name": "A", "rating": "1000"}),
        ("profile", {"display_name": "A", "rating": 0}),
        ("profile", {"display_name": "A", "chess_com_username": "https://example.test/a"}),
        ("schedule", {"days": [], "session_minutes": 34}),
        ("schedule", {"days": ["monday", "monday"], "session_minutes": 34}),
        ("schedule", {"days": ["funday"], "session_minutes": 34}),
        ("schedule", {"days": ["monday"], "session_minutes": 1441}),
        ("campaign", {"goal": "Practice", "target_date": "2028-02-30", "time_control": "15+10"}),
        ("campaign", {"goal": "Practice", "target_date": "2028-02-29", "time_control": ""}),
    ],
)
@pytest.mark.anyio
async def test_rejects_invalid_configuration(
    tmp_path: Path,
    field: str,
    value: dict[str, object],
) -> None:
    async with run_app(tmp_path / "test.sqlite3") as client:
        response = await client.post(
            "/api/configuration", json=payload() | {field: value}, headers=HEADERS
        )
        assert response.status_code == 422
        assert (await client.get("/api/configuration")).json() == {"configuration": None}


@pytest.mark.anyio
async def test_failed_onboarding_rolls_back_every_row(tmp_path: Path) -> None:
    database = tmp_path / "test.sqlite3"
    async with run_app(database) as client:
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute(
                "CREATE TRIGGER reject_settings BEFORE INSERT ON settings "
                "BEGIN SELECT RAISE(ABORT, 'test rejection'); END"
            )
        campaign = {"goal": "Practice", "target_date": "2028-02-29", "time_control": "15+10"}
        response = await client.post(
            "/api/configuration", json=payload() | {"campaign": campaign}, headers=HEADERS
        )
        assert response.status_code == 503
        assert (await client.get("/api/configuration")).json() == {"configuration": None}
        with closing(sqlite3.connect(database)) as connection, connection:
            for table in ("user_profile", "training_availability", "settings", "campaign"):
                assert connection.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
            connection.execute("DROP TRIGGER reject_settings")
        assert (
            await client.post("/api/configuration", json=payload(), headers=HEADERS)
        ).status_code == 200


@pytest.mark.anyio
async def test_settings_conflicts_and_campaign_deactivation_preserve_data(tmp_path: Path) -> None:
    database = tmp_path / "test.sqlite3"
    async with run_app(database) as client:
        initial = (await client.post("/api/configuration", json=payload(), headers=HEADERS)).json()
        changed = initial | {
            "profile": {
                "display_name": "Updated",
                "chess_com_username": "test_player",
                "rating": 1450,
            },
            "schedule": {"days": ["sunday"], "session_minutes": 22},
            "campaign": {"goal": "Practice", "target_date": "2028-02-29", "time_control": "15+10"},
        }
        assert (
            await client.put(
                "/api/configuration",
                json=changed,
                headers={"Origin": "https://foreign.example"},
            )
        ).status_code == 403
        updated = await client.put("/api/configuration", json=changed, headers=HEADERS)
        assert updated.status_code == 200
        assert updated.json() == changed | {"revision": 2}
        assert (
            await client.put("/api/configuration", json=initial, headers=HEADERS)
        ).status_code == 409
        assert (await client.get("/api/configuration")).json() == {"configuration": updated.json()}
        assert (
            await client.put(
                "/api/configuration",
                json=updated.json() | {"campaign": None},
                headers=HEADERS,
            )
        ).json()["campaign"] is None
        with closing(sqlite3.connect(database)) as connection:
            assert connection.execute("SELECT active, goal FROM campaign").fetchone() == (
                0,
                "Practice",
            )


@pytest.mark.anyio
async def test_upgrade_from_08_2_preserves_existing_database_and_snapshot(tmp_path: Path) -> None:
    database = tmp_path / "test.sqlite3"
    engine = create_database_engine(database)
    try:
        with engine.begin() as connection:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0001_foundation")
            connection.exec_driver_sql("CREATE TABLE sentinel (value TEXT)")
            connection.exec_driver_sql("INSERT INTO sentinel VALUES ('keep')")
    finally:
        engine.dispose()

    async with run_app(database) as client:
        assert (await client.get("/api/configuration")).json() == {"configuration": None}
    snapshot = pre_update_snapshot(tmp_path)
    for path, revision in [(database, "0016_analysis_verification"), (snapshot, "0001_foundation")]:
        with closing(sqlite3.connect(path)) as connection:
            assert connection.execute("SELECT value FROM sentinel").fetchone() == ("keep",)
            assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                revision,
            )
