from datetime import date
from pathlib import Path
from typing import Any

import pytest
from backup_helpers import pre_update_snapshot
from httpx import AsyncClient
from test_configuration import HEADERS
from test_planner import DAY, END, REST, exercise, mission, plan, save
from test_session import Clock, apply, running_app, seed, start

ROOT = "/api/planner/calendar"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def detail(client: AsyncClient, day: str = DAY) -> Any:
    response = await client.get(f"{ROOT}/{day}")
    assert response.is_success, response.text
    return response.json()


async def period(client: AsyncClient, start: str, end: str) -> Any:
    response = await client.get(ROOT, params={"start": start, "end": end})
    assert response.is_success, response.text
    return response.json()


def outcome(exercise_id: str, *, status: str = "completed", active_ms: int = 8_000) -> Any:
    return {
        "exercise_id": exercise_id,
        "status": status,
        "active_ms": active_ms,
        "result": "5 correct",
        "notes": "Look for checks",
        "difficulty": 3,
    }


@pytest.mark.anyio
async def test_calendar_states_boundaries_and_frozen_schedule(tmp_path: Path) -> None:
    db = tmp_path / "calendar.db"
    async with running_app(db, Clock()) as (client, service):
        saved = await seed(client)
        assert (await detail(client))["state"] == "planned"
        assert (await detail(client, REST))["state"] == "rest"
        live = (await start(client, mission(saved))).json()
        current = await detail(client)
        assert current["sessions"][0]["session"]["status"] == "in_progress"
        assert current["state"] == "planned"
        await apply(client, live, "finish", exercise_id=live["current_id"], record={})
        assert (await detail(client))["state"] == "partial"
        assert (
            await client.delete(f"/api/planner/sessions/{live['id']}", headers=HEADERS)
        ).is_success
        assert (await detail(client))["state"] == "planned"
        service.today = service.planner.calendar_today = lambda: date.fromisoformat(REST)
        assert (await detail(client))["state"] == "missed"
        configuration = (await client.get("/api/configuration")).json()
        updated = configuration["configuration"] | {
            "schedule": {"days": ["thursday"], "session_minutes": 5}
        }
        changed = await client.put(
            "/api/configuration",
            json=updated,
            headers=HEADERS,
        )
        assert changed.is_success, changed.text
        assert (await save(client, saved | {"status": "inactive"}, saved)).is_success
        historic = await detail(client)
        assert historic["state"] == "missed"
        assert historic["mission"]["id"] == mission(saved)["id"]
        assert historic["budget_minutes"] == 30
        week = await period(client, "2026-12-07", END)
        assert len(week["days"]) == 7
        assert week["stats"]["missed"] == 1
        assert week["stats"]["completion_percentage"] == 0
        new_year = await period(client, "2026-12-31", "2027-01-02")
        assert [row["day"] for row in new_year["days"]] == [
            "2026-12-31",
            "2027-01-01",
            "2027-01-02",
        ]
        assert new_year["stats"]["completion_percentage"] is None
        leap = await period(client, "2028-01-01", "2028-12-31")
        assert len(leap["days"]) == 366
        assert leap["days"][59]["day"] == "2028-02-29"


@pytest.mark.anyio
async def test_manual_record_correction_and_stale_write(tmp_path: Path) -> None:
    async with running_app(tmp_path / "calendar.db", Clock()) as (client, service):
        await seed(client)
        day = await detail(client)
        exercise_id = day["mission"]["exercises"][0]["id"]
        request = {
            "revision": 0,
            "mission_id": day["mission"]["id"],
            "version_id": day["version_id"],
            "exercises": [outcome(exercise_id)],
        }
        assert (
            await client.post(f"{ROOT}/{DAY}/manual", json=request, headers=HEADERS)
        ).status_code == 409
        service.today = lambda: date.fromisoformat(REST)
        recorded = await client.post(f"{ROOT}/{DAY}/manual", json=request, headers=HEADERS)
        assert recorded.status_code == 201, recorded.text
        event = recorded.json()
        completed = await detail(client)
        assert completed["state"] == "completed"
        assert completed["sessions"][0]["manual"]
        assert completed["active_ms"] == 8_000
        assert (await period(client, DAY, DAY))["stats"]["completion_percentage"] == 50
        assert (
            await client.post(f"{ROOT}/{DAY}/manual", json=request, headers=HEADERS)
        ).status_code == 409
        corrections = f"{ROOT}/sessions/{event['after']['id']}/corrections"
        changes = [
            outcome(exercise_id, status="skipped", active_ms=1_000)
            | {
                "notes": "Corrected",
                "result": "Revised",
                "difficulty": 5,
            }
        ]
        correction = {"revision": event["id"], "exercises": changes}
        edited = await client.post(corrections, json=correction, headers=HEADERS)
        assert edited.status_code == 201, edited.text
        assert edited.json()["before"] == event["after"]
        assert edited.json()["recorded_at"]
        assert (await client.post(corrections, json=correction, headers=HEADERS)).status_code == 409
        changed = await detail(client)
        assert changed["state"] == "partial"
        assert changed["credited_minutes"] == 0
        assert changed["active_ms"] == 1_000
        assert changed["sessions"][0]["session"]["exercises"][0]["difficulty"] == 5


@pytest.mark.anyio
async def test_multiple_executions_credit_once_and_reset_clears_correction(tmp_path: Path) -> None:
    async with running_app(tmp_path / "calendar.db", Clock()) as (client, _):
        original = await seed(client)
        first = (await start(client, mission(original))).json()
        await apply(client, first, "complete", exercise_id=first["current_id"])
        assert (await save(client, original | {"status": "inactive"}, original)).is_success
        replacement = (
            await save(client, plan(name="Replacement", exercises=[exercise(minutes=20)]))
        ).json()
        before_replacement = await period(client, DAY, DAY)
        assert before_replacement["stats"]["completed"] == 1
        assert before_replacement["stats"]["completion_percentage"] == 50
        second = (await start(client, mission(replacement))).json()
        assert (await detail(client))["state"] == "completed"
        await apply(client, second, "complete", exercise_id=second["current_id"])
        correction = await client.post(
            f"{ROOT}/sessions/{second['id']}/corrections",
            json={"revision": 0, "exercises": [outcome(second["current_id"])]},
            headers=HEADERS,
        )
        assert correction.status_code == 201, correction.text
        day = await detail(client)
        assert len(day["sessions"]) == 2
        assert day["credited_minutes"] == 20
        assert day["active_ms"] == 8_000
        summary = await client.get("/api/planner/sessions", params={"day": DAY})
        assert summary.json()["corrected"]
        assert summary.json()["exercises"][0]["notes"] == "Look for checks"
        assert day["sessions"][1]["changes"][0]["before"]["exercises"][0]["notes"] == ""
        assert (
            await client.delete(f"/api/planner/sessions/{second['id']}", headers=HEADERS)
        ).is_success
        day = await detail(client)
        assert day["state"] == "completed" and day["active_ms"] == 0
        assert day["credited_minutes"] == 15
        assert [item["session"]["id"] for item in day["sessions"]] == [first["id"]]


@pytest.mark.anyio
async def test_reschedule_reuses_date_budget_and_keeps_provenance(tmp_path: Path) -> None:
    async with running_app(tmp_path / "calendar.db", Clock()) as (client, service):
        saved = await seed(client)
        original = await detail(client)
        request = {"version_id": original["version_id"], "destination": REST}
        path = f"{ROOT}/{DAY}/reschedule"
        assert (await client.post(path, json=request, headers=HEADERS)).status_code == 422
        moved = await client.post(path, json=request | {"adjusted_minutes": 15}, headers=HEADERS)
        assert moved.status_code == 204, moved.text
        old_day = await detail(client)
        assert old_day["state"] == "rest"
        assert old_day["moves"][0]["destination"] == REST
        new_day = await detail(client, REST)
        assert new_day["mission"]["id"] == mission(saved)["id"]
        assert new_day["moves"][0]["source"] == DAY
        assert new_day["state"] == "planned"
        assert (await period(client, DAY, REST))["stats"]["scheduled"] == 1
        service.today = service.planner.calendar_today = lambda: date.fromisoformat(REST)
        active = (await start(client, new_day["mission"])).json()
        await apply(client, active, "complete", exercise_id=active["current_id"])
        response = await client.post(
            f"{ROOT}/{REST}/reschedule",
            json={"version_id": new_day["version_id"], "destination": "2026-12-11"},
            headers=HEADERS,
        )
        assert response.status_code == 422
        assert (await detail(client, REST))["state"] == "completed"


@pytest.mark.anyio
async def test_migration_from_session_presence_keeps_executions(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    from alembic import command
    from alembic.config import Config

    from backend.core.config import PROJECT_ROOT
    from backend.database.connection import create_database_engine

    db = tmp_path / "calendar.db"
    async with running_app(db, Clock()) as (client, service):
        saved = await seed(client)
        started = (await start(client, mission(saved))).json()
        finished = await apply(
            client,
            started,
            "complete",
            exercise_id=started["current_id"],
            record={
                "notes": "Before the calendar existed",
            },
        )
        expected_version = finished["version_id"]
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    engine = create_database_engine(db)
    try:
        with engine.begin() as connection:
            cfg.attributes["connection"] = connection
            command.downgrade(cfg, "0007_session_presence")
    finally:
        engine.dispose()

    async with running_app(db, Clock()) as (client, _):
        migrated = await detail(client)
        assert migrated["state"] == "completed"
        assert migrated["version_id"] == expected_version
        assert migrated["sessions"][0]["session"] == finished
        assert (await client.get("/api/planner/plans")).json() == [saved]
    backup = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0007_session_presence",
        )
        assert connection.execute("SELECT notes FROM exercise_execution").fetchone() == (
            "Before the calendar existed",
        )


@pytest.mark.anyio
async def test_reschedule_rechecks_resources_and_destination_capacity(tmp_path: Path) -> None:
    async with running_app(tmp_path / "calendar.db", Clock()) as (client, _):
        resources = {item["name"]: item for item in (await client.get("/api/resources")).json()}
        resource = resources["Chess.com Puzzles"]
        await seed(client, exercises=[exercise(resource_id=resource["id"], confirm_access=True)])
        day = await detail(client)
        path = f"{ROOT}/{DAY}/reschedule"
        request = {
            "version_id": day["version_id"],
            "destination": REST,
            "adjusted_minutes": 15,
        }
        rejected = await client.post(path, json=request, headers=HEADERS)
        assert rejected.status_code == 422 and "Confirm access" in rejected.text
        request["confirmed_resources"] = [resource["id"]]
        too_short = await client.post(
            path, json=request | {"adjusted_minutes": 14}, headers=HEADERS
        )
        assert too_short.status_code == 422 and "day allows 14" in too_short.text
        fields = {
            key: value for key, value in resource.items() if key not in {"id", "origin", "archived"}
        }
        assert (
            await client.put(
                f"/api/resources/{resource['id']}",
                json=fields | {"availability": "available", "access_status": "no_access"},
                headers=HEADERS,
            )
        ).is_success
        unavailable = await client.post(path, json=request, headers=HEADERS)
        assert unavailable.status_code == 422 and "unavailable" in unavailable.text
        assert (await detail(client))["state"] == "planned"
        assert not (await detail(client))["moves"]


@pytest.mark.anyio
async def test_reschedule_checks_occupied_dates_and_weekly_budget(tmp_path: Path) -> None:
    async with running_app(tmp_path / "calendar.db", Clock()) as (client, _):
        saved = await seed(client)
        edited = (await client.get("/api/planner/plans")).json()[0]
        friday = "2026-12-11"
        edited["phases"][0]["weeks"][0]["missions"].append(
            mission(plan(day=friday, exercises=[exercise(minutes=25)]))
        )
        assert (await save(client, edited, saved)).is_success
        day = await detail(client)
        path = f"{ROOT}/{DAY}/reschedule"
        request = {"version_id": day["version_id"], "destination": friday}
        occupied = await client.post(path, json=request, headers=HEADERS)
        assert occupied.status_code == 422 and "already has" in occupied.text
        profile = (await client.get("/api/configuration")).json()["configuration"]
        assert (
            await client.put(
                "/api/configuration",
                json=profile
                | {"schedule": {"days": ["wednesday", "friday"], "session_minutes": 10}},
                headers=HEADERS,
            )
        ).is_success
        exceeded = await client.post(
            path,
            json=request | {"destination": REST, "adjusted_minutes": 15},
            headers=HEADERS,
        )
        assert exceeded.status_code == 422 and "week exceeds" in exceeded.text
        assert (await detail(client, REST))["state"] == "rest"
        assert (await detail(client))["version_id"] == day["version_id"]
