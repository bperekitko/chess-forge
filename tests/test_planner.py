import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from backup_helpers import pre_update_snapshot
from httpx import AsyncClient, Response
from test_configuration import HEADERS, run_app

from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine
from backend.modules.library.models import ResourceInput
from backend.modules.library.store import ResourceStore
from backend.modules.profile.schema import Configuration
from backend.modules.profile.store import ProfileStore

ROOT = "/api/planner"
START = "2026-12-07"
DAY = "2026-12-09"
REST = "2026-12-10"
END = "2026-12-13"
CAMPAIGN = {"goal": "Practice endgames", "target_date": "2027-01-30", "time_control": "15+10"}
SETUP = {
    "profile": {"display_name": "Planner test player"},
    "schedule": {"days": ["wednesday", "friday"], "session_minutes": 30},
    "campaign": CAMPAIGN,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def exercise(**fields: Any) -> dict[str, Any]:
    return {"name": "Calculation", "exercise_type": "study", "minutes": 15, **fields}


def plan(
    day: str = DAY,
    adjustment: int | None = None,
    exercises: list[dict[str, Any]] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    return {
        "name": "Endgames and calculation",
        "starts_on": START,
        "ends_on": END,
        "status": "active",
        "phases": [
            {
                "name": "First phase",
                "starts_on": START,
                "ends_on": END,
                "weeks": [
                    {
                        "starts_on": START,
                        "missions": [
                            {
                                "day": day,
                                "objective": "Improve calculation",
                                "adjusted_minutes": adjustment,
                                "exercises": [exercise()] if exercises is None else exercises,
                            }
                        ],
                    }
                ],
            }
        ],
        **fields,
    }


def mission(saved: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = saved["phases"][0]["weeks"][0]["missions"][0]
    return result


async def setup(client: AsyncClient) -> None:
    assert (await client.post("/api/configuration", json=SETUP, headers=HEADERS)).status_code == 200


async def save(
    client: AsyncClient,
    body: dict[str, Any],
    saved: dict[str, Any] | None = None,
) -> Response:
    if saved is None:
        return await client.post(f"{ROOT}/plans", json=body, headers=HEADERS)
    editable = {
        key: value for key, value in body.items() if key not in {"id", "warnings", "campaign_goal"}
    }
    return await client.put(
        f"{ROOT}/plans/{saved['id']}",
        json=editable | {"revision": saved["revision"]},
        headers=HEADERS,
    )


@pytest.mark.anyio
async def test_manual_revision_today_and_campaign_survive_restart(tmp_path: Path) -> None:
    db = tmp_path / "planner.sqlite3"
    async with run_app(db) as client:
        await setup(client)
        context = (await client.get(f"{ROOT}/context")).json()
        assert context["campaign_goal"] == CAMPAIGN["goal"]
        assert (await client.get(f"{ROOT}/today", params={"day": DAY})).json()[
            "state"
        ] == "training_day"
        assert (await client.get(f"{ROOT}/today", params={"day": REST})).json()["state"] == "rest"
        drafts = await save(client, plan(status="inactive", phases=[]))
        assert drafts.status_code == 201
        assert drafts.json()["campaign_id"] is None
        response = await save(
            client,
            plan(
                campaign_id=context["campaign_id"],
                exercises=[
                    exercise(name="First"),
                    exercise(name="Second"),
                ],
            ),
        )
        assert response.status_code == 201, response.text
        first = response.json()
        assert first["campaign_goal"] == CAMPAIGN["goal"]
        assert first["revision"] == 1
        scheduled = mission(first)
        draft = (await client.get(f"{ROOT}/plans")).json()[0]
        updated = mission(draft)
        updated["exercises"].reverse()
        updated["exercises"][0]["instructions"] = "Find three candidate moves."
        updated["day"] = "2026-12-11"
        response = await save(client, draft, first)
        assert response.status_code == 200, response.text
        second = response.json()
        assert second["revision"] == 2
        assert mission(second)["id"] == scheduled["id"]
        assert mission(second)["exercises"][0]["id"] == scheduled["exercises"][1]["id"]
        assert (await save(client, draft, first)).status_code == 409
        with closing(sqlite3.connect(db)) as connection:
            assert connection.execute("SELECT COUNT(*) FROM training_plan_version").fetchone() == (
                3,
            )
            assert connection.execute(
                "SELECT COUNT(*) FROM daily_mission WHERE day = ?",
                (DAY,),
            ).fetchone() == (1,)

    async with run_app(db) as client:
        assert len((await client.get(f"{ROOT}/templates")).json()) == 2
        assert (await client.get(f"{ROOT}/today", params={"day": DAY})).json()[
            "state"
        ] == "training_day"
        today = (await client.get(f"{ROOT}/today", params={"day": "2026-12-11"})).json()
        assert today["mission"] == mission(second)


@pytest.mark.anyio
async def test_budget_rest_overrides_changed_schedule_and_active_plan_conflict(
    tmp_path: Path,
) -> None:
    async with run_app(tmp_path / "planner.sqlite3") as client:
        await setup(client)
        for draft in (plan(REST), plan(exercises=[exercise(minutes=31)]), plan(REST, 12)):
            assert (await save(client, draft)).status_code == 422
        first = (await save(client, plan(REST, 20))).json()
        assert mission(first)["adjusted_minutes"] == 20
        assert (await save(client, plan(status="active"))).status_code == 409
        assert len((await client.get(f"{ROOT}/plans")).json()) == 1
        archived = await save(client, first | {"status": "archived"}, first)
        assert archived.status_code == 200
        assert archived.json()["status"] == "archived"
        assert mission(archived.json()) == mission(first)
        second = (await save(client, plan())).json()
        profile = (await client.get("/api/configuration")).json()["configuration"]
        response = await client.put(
            "/api/configuration",
            json=profile
            | {
                "schedule": {"days": ["friday"], "session_minutes": 5},
            },
            headers=HEADERS,
        )
        assert response.status_code == 200
        existing = (await client.get(f"{ROOT}/plans")).json()[0]
        assert existing["revision"] == second["revision"]
        assert existing["warnings"][0]["day"] == DAY
        assert (
            await save(client, existing | {"objective": "Kept plans"}, second)
        ).status_code == 200
        assert (await client.get(f"{ROOT}/today", params={"day": DAY})).json()["state"] == "mission"


@pytest.mark.anyio
async def test_template_snapshots_and_resource_constraints(tmp_path: Path) -> None:
    async with run_app(tmp_path / "planner.sqlite3") as client:
        await setup(client)
        resources = {
            resource["name"]: resource for resource in (await client.get("/api/resources")).json()
        }
        unknown = resources["Chess.com Puzzles"]["id"]
        free = resources["Lichess Puzzles"]
        response = await client.post(
            f"{ROOT}/templates",
            json=exercise(
                name="Reusable",
                resource_id=free["id"],
                instructions="Original template",
            ),
            headers=HEADERS,
        )
        assert response.status_code == 201
        template = response.json()
        assigned = exercise(
            name=template["name"],
            resource_id=free["id"],
            template_id=template["id"],
            instructions=template["instructions"],
        )
        assert (
            await save(client, plan(exercises=[exercise(resource_id=unknown)]))
        ).status_code == 422
        accepted = exercise(resource_id=unknown, confirm_access=True)
        first = (await save(client, plan(exercises=[assigned, accepted]))).json()
        unknown_resource = {
            key: value
            for key, value in resources["Chess.com Puzzles"].items()
            if key not in {"id", "origin", "archived"}
        }
        blocked = await client.put(
            f"/api/resources/{unknown}",
            json=unknown_resource | {"availability": "available", "access_status": "no_access"},
            headers=HEADERS,
        )
        assert blocked.status_code == 200
        assert (
            await save(client, plan(status="inactive", exercises=[accepted]))
        ).status_code == 422
        available = await client.put(
            f"/api/resources/{unknown}", json=unknown_resource, headers=HEADERS
        )
        assert available.status_code == 200
        edit = exercise(name="Edited", revision=template["revision"], resource_id=free["id"])
        assert (
            await client.put(f"{ROOT}/templates/{template['id']}", json=edit, headers=HEADERS)
        ).status_code == 200
        assert (
            await client.put(f"{ROOT}/templates/{template['id']}", json=edit, headers=HEADERS)
        ).status_code == 409
        assert (
            await client.post(
                f"{ROOT}/templates/{template['id']}/archive?revision=2", headers=HEADERS
            )
        ).status_code == 204
        assert (
            await save(client, plan(status="inactive", exercises=[assigned]))
        ).status_code == 422
        assert (
            await client.post(f"/api/resources/{free['id']}/archive", headers=HEADERS)
        ).status_code == 204
        assert (
            await save(
                client, plan(status="inactive", exercises=[exercise(resource_id=free["id"])])
            )
        ).status_code == 422
        current = (await client.get(f"{ROOT}/plans")).json()[0]
        assert current["id"] == first["id"]
        assert mission(current)["exercises"][0]["instructions"] == "Original template"
        assert current["warnings"] == [
            {"day": DAY, "message": "Lichess Puzzles is archived or unavailable."}
        ]
        assert (await save(client, current | {"objective": "Continue"}, first)).status_code == 200
        today = (await client.get(f"{ROOT}/today", params={"day": DAY})).json()
        assert today["resources"][free["id"]] == "Lichess Puzzles"


@pytest.mark.anyio
async def test_invalid_moves_rollback_and_local_boundary(tmp_path: Path) -> None:
    db = tmp_path / "planner.sqlite3"
    async with run_app(db) as client:
        await setup(client)
        assert (await client.post(f"{ROOT}/plans", json=plan())).status_code == 403
        assert (
            await client.get(f"{ROOT}/plans", headers={"Sec-Fetch-Site": "cross-site"})
        ).status_code == 403
        base = (await save(client, plan())).json()
        invalid = (await client.get(f"{ROOT}/plans")).json()[0]
        mission(invalid)["day"] = REST
        assert (await save(client, invalid, base)).status_code == 422
        assert (
            await save(client, base | {"status": "archived", "name": "Combined edit"}, base)
        ).status_code == 422
        invalid = plan(status="inactive")
        duplicate = invalid["phases"][0]["weeks"][0]["missions"]
        duplicate.append(duplicate[0])
        assert (await save(client, invalid)).status_code == 422
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.execute(
                "CREATE TRIGGER reject_exercise BEFORE INSERT ON scheduled_exercise "
                "BEGIN SELECT RAISE(ABORT, 'fixture rejection'); END"
            )
        assert (await save(client, base | {"name": "Storage failure"}, base)).status_code == 503
        assert (await client.get(f"{ROOT}/plans")).json() == [base]


@pytest.mark.anyio
async def test_migration_from_library_preserves_data_and_snapshot(tmp_path: Path) -> None:
    db = tmp_path / "planner.sqlite3"
    engine = create_database_engine(db)
    try:
        with engine.begin() as connection:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0003_library")
        saved_profile = ProfileStore(engine).create(Configuration.model_validate(SETUP))
        saved_resource = ResourceStore(engine).create(
            ResourceInput(name="Notebook", resource_type="book")
        )
    finally:
        engine.dispose()

    async with run_app(db) as client:
        profile = (await client.get("/api/configuration")).json()["configuration"]
        assert profile == saved_profile.model_dump(mode="json")
        resource = (await client.get(f"/api/resources/{saved_resource.id}")).json()
        assert resource == saved_resource.model_dump(mode="json")
        assert (await client.get(f"{ROOT}/plans")).json() == []
    snapshot = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(snapshot)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0003_library",
        )
        assert connection.execute("SELECT name FROM resource").fetchone() == ("Notebook",)


@pytest.mark.anyio
async def test_adjacent_phases_can_share_a_calendar_week(tmp_path: Path) -> None:
    async with run_app(tmp_path / "planner.sqlite3") as client:
        await setup(client)
        first = plan()
        phase = first["phases"][0]
        phase["ends_on"] = DAY
        second = plan(day="2026-12-11")["phases"][0]
        second["starts_on"] = REST
        second["name"] = "Second phase"
        first["phases"].append(second)
        response = await save(client, first)
        assert response.status_code == 201, response.text
        assert [
            (phase["name"], phase["weeks"][0]["starts_on"]) for phase in response.json()["phases"]
        ] == [("First phase", START), ("Second phase", START)]
        second["starts_on"] = DAY
        assert (await save(client, first | {"status": "inactive"})).status_code == 422
