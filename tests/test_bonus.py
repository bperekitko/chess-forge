from pathlib import Path
from typing import Any

import pytest
from backup_helpers import pre_update_snapshot
from httpx import AsyncClient, Response
from test_calendar import ROOT, detail, outcome
from test_configuration import HEADERS
from test_dashboard import local_clock, overview
from test_planner import DAY, SETUP, exercise, mission, plan, save, setup
from test_session import Clock, apply, running_app, start, train

BONUS = "/api/planner/sessions/bonus"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def template(client: AsyncClient, name: str, **fields: Any) -> Any:
    response = await client.post(
        "/api/planner/templates", headers=HEADERS, json=exercise(name=name, **fields)
    )
    assert response.is_success, response.text
    return response.json()


async def preview(client: AsyncClient, minutes: int) -> Any:
    response = await client.post(f"{BONUS}/preview", headers=HEADERS, json={"minutes": minutes})
    assert response.is_success, response.text
    return response.json()


async def start_bonus(client: AsyncClient, draft: dict[str, Any]) -> Response:
    return await client.post(
        BONUS,
        headers=HEADERS,
        json={key: draft[key] for key in ("id", "day", "minutes", "templates")},
    )


@pytest.mark.anyio
async def test_bonus_without_program_selection_recovery_correction_and_reset(
    tmp_path: Path,
) -> None:
    db = tmp_path / "bonus.db"
    clock = Clock()
    async with running_app(db, clock) as (client, service):
        profile = await client.post(
            "/api/configuration", json=SETUP | {"campaign": None}, headers=HEADERS
        )
        assert profile.is_success, profile.text
        archived = await template(client, "Archived short exercise", minutes=2)
        archived_response = await client.post(
            f"/api/planner/templates/{archived['id']}/archive",
            params={"revision": archived["revision"]},
            headers=HEADERS,
        )
        assert archived_response.status_code == 204
        first = await template(client, "Bonus first", minutes=4)
        second = await template(client, "Bonus second", minutes=4)
        assert (await client.get(BONUS)).json() == {
            "day": DAY,
            "available": True,
            "default_minutes": 30,
        }
        absent = await client.post(f"{BONUS}/preview", headers=HEADERS, json={"minutes": 2})
        assert absent.status_code == 422 and "No available exercise" in absent.text
        assert (
            await client.post(f"{BONUS}/preview", headers=HEADERS, json={"minutes": 31})
        ).status_code == 422
        draft = await preview(client, 4)
        assert (await overview(client))["lifetime_sessions"] == 0
        assert (await client.get("/api/planner/plans")).json() == []
        started = await start_bonus(client, draft)
        assert started.is_success, started.text
        session = started.json()
        assert session["kind"] == "bonus" and session["version_id"] is None
        assert (await start_bonus(client, draft)).json()["id"] == session["id"]
        assert not (await client.get(BONUS)).json()["available"]
        blocked = await start_bonus(client, draft | {"id": first["id"]})
        assert blocked.status_code == 409
        train(clock, service, session["id"], 2_500)
        await apply(client, session, "pause")

    async with running_app(db, clock) as (client, _):
        restored = (await client.get("/api/planner/sessions")).json()
        assert restored["kind"] == "bonus"
        assert not restored["running"] and restored["active_ms"] == 2_500
        completed = await apply(
            client,
            restored,
            "complete",
            exercise_id=restored["current_id"],
            record={"result": "3/3", "notes": "Check checks", "difficulty": 4},
        )
        assert completed["exercises"][0]["notes"] == "Check checks"
        earned = await overview(client)
        assert earned["current_streak"] == earned["longest_streak"] == 1
        assert earned["lifetime_sessions"] == 1 and earned["active_ms"] == 2_500
        assert earned["week"] == earned["month"] == {"scheduled": 0, "completed": 0}
        assert earned["perfect_weeks"] == 0
        day = await detail(client)
        assert day["state"] == "completed" and day["bonus_only"]
        assert day["mission"] is None and day["sessions"][0]["session"]["kind"] == "bonus"
        newer = await preview(client, 4)
        performed = draft["templates"][0]["id"]
        assert newer["templates"][0]["id"] == ({first["id"], second["id"]} - {performed}).pop()
        corrected = await client.post(
            f"{ROOT}/sessions/{session['id']}/corrections",
            headers=HEADERS,
            json={"revision": 0, "exercises": [outcome(restored["current_id"], status="skipped")]},
        )
        assert corrected.is_success, corrected.text
        updated = await overview(client)
        assert updated["current_streak"] == 0 and updated["active_ms"] == 8_000
        assert (await detail(client))["state"] == "rest"
        assert (
            await client.delete(f"/api/planner/sessions/{session['id']}", headers=HEADERS)
        ).is_success
        assert (await overview(client))["lifetime_sessions"] == 0


@pytest.mark.anyio
async def test_bonus_cannot_replace_regular_credit_or_duplicate_streak(tmp_path: Path) -> None:
    async with running_app(tmp_path / "bonus.db", Clock()) as (client, service):
        change_day = local_clock(service, DAY)
        await setup(client)
        program = (await save(client, plan())).json()
        await template(client, "Optional exercise", minutes=4)
        assert not (await client.get(BONUS)).json()["available"]
        regular = (await start(client, mission(program))).json()
        await apply(client, regular, "complete", exercise_id=regular["current_id"])
        assert (await client.get(BONUS)).json()["available"]
        for action in ("skip", "complete"):
            started = (await start_bonus(client, await preview(client, 4))).json()
            await apply(client, started, action, exercise_id=started["current_id"])
            data = await overview(client)
            assert data["current_streak"] == 1
            assert data["week"] == data["month"] == {"scheduled": 1, "completed": 1}
        assert (await overview(client))["lifetime_sessions"] == 3
        assert len((await detail(client))["sessions"]) == 3
        reset = await client.delete(f"/api/planner/sessions/{regular['id']}", headers=HEADERS)
        assert reset.is_success, reset.text
        assert (await overview(client))["current_streak"] == 0
        change_day("2026-12-10")
        data = await overview(client)
        assert data["current_streak"] == 0 and data["lifetime_sessions"] == 2
        assert data["week"] == {"scheduled": 1, "completed": 0}
        assert (await detail(client, DAY))["state"] == "missed"


@pytest.mark.anyio
async def test_bonus_checks_latest_resource_access_and_template_revision(tmp_path: Path) -> None:
    async with running_app(tmp_path / "bonus.db", Clock()) as (client, _):
        await setup(client)
        resource = await client.post(
            "/api/resources",
            headers=HEADERS,
            json={
                "name": "Private material",
                "resource_type": "book",
                "access_model": "paid",
                "availability": "available",
                "access_status": "unknown",
            },
        )
        assert resource.is_success, resource.text
        saved = resource.json()
        data = {
            key: value for key, value in saved.items() if key not in {"id", "archived", "origin"}
        }
        await template(client, "Requires owned material", minutes=4, resource_id=saved["id"])
        no_access = await client.post(f"{BONUS}/preview", headers=HEADERS, json={"minutes": 4})
        assert no_access.status_code == 422
        path = f"/api/resources/{saved['id']}"
        assert (
            await client.put(path, headers=HEADERS, json=data | {"access_status": "owned"})
        ).is_success
        draft = await preview(client, 4)
        assert draft["exercises"][0]["resource_id"] == saved["id"]
        assert (
            await client.put(path, headers=HEADERS, json=data | {"access_status": "no_access"})
        ).is_success
        assert (await start_bonus(client, draft)).status_code == 409
        assert (await overview(client))["lifetime_sessions"] == 0


@pytest.mark.anyio
async def test_migration_preserves_regular_execution_and_correction(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    from alembic import command
    from alembic.config import Config

    from backend.core.config import PROJECT_ROOT
    from backend.database.connection import create_database_engine

    db = tmp_path / "previous.db"
    async with running_app(db, Clock()) as (client, _):
        await setup(client)
        scheduled = mission((await save(client, plan())).json())
        active = (await start(client, scheduled)).json()
        await apply(client, active, "complete", exercise_id=active["current_id"])
        corrected = await client.post(
            f"{ROOT}/sessions/{active['id']}/corrections",
            json={"revision": 0, "exercises": [outcome(active["current_id"])]},
            headers=HEADERS,
        )
        assert corrected.is_success, corrected.text
        previous = await detail(client)

    engine = create_database_engine(db)
    try:
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0008_calendar_history")
    finally:
        engine.dispose()

    async with running_app(db, Clock()) as (client, _):
        assert await detail(client) == previous
        assert (await overview(client))["active_ms"] == 8_000

    backup = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0008_calendar_history",
        )
        assert connection.execute(
            "SELECT json_extract(after, '$.kind') FROM session_history_change"
        ).fetchone() == (None,)
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT kind FROM training_session").fetchone() == ("regular",)
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name = 'training_session_one_unfinished'"
        ).fetchone()
