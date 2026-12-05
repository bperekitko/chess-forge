import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from backup_helpers import pre_update_snapshot
from test_configuration import HEADERS, payload, run_app

from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine
from backend.modules.profile.schema import Configuration
from backend.modules.profile.store import ProfileStore


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


RESOURCES = "/api/resources"


@pytest.mark.anyio
async def test_catalogue_is_stable_and_preserves_edits_and_archive(tmp_path: Path) -> None:
    database = tmp_path / "library.sqlite3"
    async with run_app(database) as client:
        response = await client.get(RESOURCES)
        assert response.headers["cache-control"] == "no-store"
        catalogue = {item["name"]: item for item in response.json()}
        assert set(catalogue) == {
            "Chess.com Lessons",
            "Chess.com Puzzles",
            "Chessable",
            "ChessTempo",
            "Lichess Practice",
            "Lichess Puzzles",
        }
        free = {name for name, item in catalogue.items() if item["access_model"] == "free"}
        assert free == {"Lichess Practice", "Lichess Puzzles"}
        for name, item in catalogue.items():
            assert UUID(item["id"]).version == 5
            assert item["origin"] == "built_in"
            assert item["availability"] == ("available" if name in free else "unknown")
            assert item["access_status"] == "unknown"
        target = catalogue["Lichess Puzzles"]
        target_id = target["id"]
        data = {
            key: value for key, value in target.items() if key not in {"id", "origin", "archived"}
        }
        updated = await client.put(
            f"{RESOURCES}/{target_id}",
            json=data | {"availability": "unavailable", "access_status": "no_access"},
            headers=HEADERS,
        )
        assert updated.json()["availability"] == "unavailable"
        archived_id = catalogue["Lichess Practice"]["id"]
        assert (
            await client.post(f"{RESOURCES}/{archived_id}/archive", headers=HEADERS)
        ).status_code == 204

    async with run_app(database) as client:
        active = (await client.get(RESOURCES)).json()
        assert {item["id"] for item in active} == {
            item["id"] for item in catalogue.values() if item["id"] != archived_id
        }
        assert len(active) == 5
        assert (await client.get(f"{RESOURCES}/{target_id}")).json() == updated.json()
        (archived,) = (await client.get(RESOURCES, params={"archived": "true"})).json()
        assert archived["id"] == archived_id


@pytest.mark.anyio
async def test_create_update_filter_and_archive_resources_across_restarts(tmp_path: Path) -> None:
    database = tmp_path / "library.sqlite3"
    data = {
        "name": "  Łódź Rook Endgames  ",
        "resource_type": "book",
        "category": "Endgames",
        "competency_labels": [" Rook Activity "],
        "difficulty": "Advanced",
        "recommended_level": "Club",
        "reference": "Chapter 2",
        "url": "https://example.com/rook",
        "access_model": "paid",
        "availability": "available",
        "access_status": "owned",
    }
    async with run_app(database) as client:
        response = await client.post(RESOURCES, json=data, headers=HEADERS)
        assert response.status_code == 201
        created = response.json()
        resource_id = created["id"]
        assert UUID(resource_id).version == 4
        assert created == data | {
            "name": "Łódź Rook Endgames",
            "id": resource_id,
            "competency_labels": ["Rook Activity"],
            "description": None,
            "origin": "user_defined",
            "archived": False,
        }
        query = {
            "q": "łÓdŹ",
            "resource_type": "book",
            "category": "endgames",
            "availability": "available",
            "access_model": "paid",
        }
        assert (await client.get(RESOURCES, params=query)).json() == [created]
        for field in query:
            other = {
                "q": "%",
                "resource_type": "video",
                "category": "Tactics",
                "availability": "unknown",
                "access_model": "free",
            }[field]
            assert (await client.get(RESOURCES, params=query | {field: other})).json() == []
        changed = data | {"name": "Rook handbook", "url": None, "access_status": "no_access"}
        response = await client.put(f"{RESOURCES}/{resource_id}", json=changed, headers=HEADERS)
        updated = response.json()
        assert response.status_code == 200
        assert updated["id"] == resource_id
        assert updated["reference"] == "Chapter 2"
        filters = {"q": "handbook", "availability": "unavailable"}
        assert (await client.get(RESOURCES, params=filters)).json() == [updated]

    async with run_app(database) as client:
        assert (await client.get(f"{RESOURCES}/{resource_id}")).json() == updated
        for _ in range(2):
            assert (
                await client.post(f"{RESOURCES}/{resource_id}/archive", headers=HEADERS)
            ).status_code == 204
        assert (await client.get(RESOURCES, params={"q": "handbook"})).json() == []
        assert (await client.get(f"{RESOURCES}/{resource_id}")).json() == updated | {
            "archived": True
        }
        assert (
            await client.put(f"{RESOURCES}/{resource_id}", json=data, headers=HEADERS)
        ).status_code == 404


@pytest.mark.anyio
async def test_validation_security_and_atomic_library_writes(tmp_path: Path) -> None:
    database = tmp_path / "library.sqlite3"
    async with run_app(database) as client:
        for resource_type in ("book", "course", "material", "position", "tool", "video"):
            response = await client.post(
                RESOURCES,
                json={"name": resource_type, "resource_type": resource_type},
                headers=HEADERS,
            )
            assert response.status_code == 201
            assert response.json()["url"] is None
            assert response.json()["availability"] == "unknown"
        data = {"name": "Local notes", "resource_type": "material"}
        for invalid in (
            {"name": " "},
            {"name": "a" * 121},
            {"origin": "built_in"},
            {"resource_type": "puzzle_bank"},
            {"availability": "owned"},
            {"access_model": "unknown"},
            {"competency_labels": [""]},
            {"competency_labels": ["fork,pin"]},
            {"competency_labels": ["Fork"] * 21},
            {"url": "javascript:alert(1)"},
            {"url": "file:///tmp/notes"},
            {"url": "//example.com"},
            {"url": "https://user:pass@example.com"},
            {"url": "https://example.com/a b"},
            {"url": "http://example.com\\other"},
        ):
            response = await client.post(RESOURCES, json=data | invalid, headers=HEADERS)
            assert response.status_code == 422, invalid
        for headers in ({}, {"Origin": "https://example.com"}, {"Sec-Fetch-Site": "cross-site"}):
            assert (await client.post(RESOURCES, json=data, headers=headers)).status_code == 403
        assert (await client.get(RESOURCES, headers={"Host": "example.com"})).status_code == 400
        assert (
            await client.get(RESOURCES, headers={"Sec-Fetch-Site": "cross-site"})
        ).status_code == 403
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute(
                "CREATE TRIGGER reject_resource_access BEFORE INSERT ON resource_access "
                "BEGIN SELECT RAISE(ABORT, 'test rejection'); END"
            )
        assert (await client.post(RESOURCES, json=data, headers=HEADERS)).status_code == 503
        with closing(sqlite3.connect(database)) as connection:
            assert connection.execute(
                "SELECT count(*) FROM resource WHERE name = 'Local notes'"
            ).fetchone() == (0,)


@pytest.mark.anyio
async def test_library_migration_keeps_08_3_configuration_and_snapshots_before_upgrade(
    tmp_path: Path,
) -> None:
    database = tmp_path / "library.sqlite3"
    engine = create_database_engine(database)
    try:
        with engine.begin() as connection:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0002_profile")
        previous = ProfileStore(engine).create(
            Configuration.model_validate(
                payload()
                | {
                    "campaign": {
                        "goal": "Practice",
                        "target_date": "2028-07-14",
                        "time_control": "15+10",
                    }
                }
            )
        )
    finally:
        engine.dispose()

    async with run_app(database) as client:
        configuration = (await client.get("/api/configuration")).json()["configuration"]
        assert configuration == previous.model_dump(mode="json")
        assert len((await client.get(RESOURCES)).json()) == 6

    snapshot = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(snapshot)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0002_profile",
        )
        assert connection.execute("SELECT display_name FROM user_profile").fetchone() == (
            "Test Player",
        )
        assert connection.execute("SELECT goal FROM campaign").fetchone() == ("Practice",)
        assert (
            connection.execute("SELECT name FROM sqlite_master WHERE name = 'resource'").fetchone()
            is None
        )
