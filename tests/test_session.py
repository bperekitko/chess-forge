import asyncio
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from backup_helpers import pre_update_snapshot
from httpx import ASGITransport, AsyncClient, Response
from test_configuration import HEADERS, ORIGIN
from test_plan_import import approve, preview
from test_plan_import import fixture as import_fixture
from test_planner import DAY, exercise, mission, plan, save, setup

from backend.app import create_app
from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine
from backend.modules.session.guided import GUIDED_SCENARIOS, GuidedStep
from backend.modules.session.service import PRESENCE_GRACE_MS, TrainingSessions

SESSIONS = "/api/planner/sessions"
RECORD = {"result": "12 / 15", "notes": "Check the last variation.", "difficulty": 4}


class Clock:
    ms = 100_000

    def now(self) -> int:
        return self.ms

    def advance(self, milliseconds: int) -> None:
        self.ms += milliseconds


def train(clock: Clock, service: TrainingSessions, session_id: str, milliseconds: int) -> None:
    while milliseconds:
        elapsed = min(milliseconds, 2_000)
        clock.advance(elapsed)
        service.keep_alive(UUID(session_id))
        milliseconds -= elapsed


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@asynccontextmanager
async def running_app(
    db: Path, clock: Clock
) -> AsyncIterator[tuple[AsyncClient, TrainingSessions]]:
    app = create_app(db)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        sessions: TrainingSessions = app.state.training_sessions
        sessions.clock = clock.now
        sessions.today = lambda: date.fromisoformat(DAY)
        sessions.planner.calendar_today = sessions.today
        yield client, sessions


async def status(client: AsyncClient) -> Any:
    response = await client.get(SESSIONS, params={"day": DAY})
    assert response.is_success, response.text
    return response.json()


async def seed(client: AsyncClient, **fields: Any) -> Any:
    await setup(client)
    response = await save(client, plan(**fields))
    assert response.is_success, response.text
    return response.json()


async def start(client: AsyncClient, scheduled: dict[str, Any]) -> Response:
    return await client.post(
        SESSIONS, json={"mission_id": scheduled["id"], "day": scheduled["day"]}, headers=HEADERS
    )


async def send(
    client: AsyncClient, session: dict[str, Any], action: str, **fields: Any
) -> Response:
    return await client.post(
        f"{SESSIONS}/{session['id']}",
        json={"revision": session["revision"], "action": action, **fields},
        headers=HEADERS,
    )


async def apply(client: AsyncClient, session: dict[str, Any], action: str, **fields: Any) -> Any:
    response = await send(client, session, action, **fields)
    assert response.is_success, response.text
    return response.json()


@pytest.mark.anyio
async def test_timer_duplicates_and_full_completion(tmp_path: Path) -> None:
    clock = Clock()
    async with running_app(tmp_path / "session.db", clock) as (client, service):
        saved = await seed(
            client,
            adjustment=10,
            exercises=[exercise(name="First", minutes=4), exercise(name="Second", minutes=6)],
        )
        scheduled = mission(saved)
        assert await status(client) is None
        assert (await start(client, scheduled | {"day": "2026-12-10"})).status_code == 422
        first, retry = await asyncio.gather(start(client, scheduled), start(client, scheduled))
        assert first.is_success and retry.is_success, (first.text, retry.text)
        session = first.json()
        first_id, second_id = (item["id"] for item in scheduled["exercises"])
        assert session["id"] == retry.json()["id"]
        assert session["running"] and session["current_id"] == first_id
        train(clock, service, session["id"], 12_250)
        assert (await status(client))["active_ms"] == 12_250
        paused = await apply(client, session, "pause")
        assert not paused["running"]
        assert (await send(client, paused, "pause")).status_code == 409
        clock.advance(400_000)
        assert (await status(client))["active_ms"] == 12_250
        running = await apply(client, paused, "resume")
        train(clock, service, session["id"], 235_000)
        service.checkpoint()
        clock.advance(2_000)
        overtime = await status(client)
        assert overtime["status"] == "in_progress"
        assert overtime["current_id"] == first_id
        assert overtime["active_ms"] == 249_250
        assert overtime["completion_percentage"] == 0
        second = await apply(client, running, "complete", exercise_id=first_id, record=RECORD)
        assert second["running"] and second["current_id"] == second_id
        assert second["completion_percentage"] == 40
        assert second["exercises"][0]["active_ms"] == 249_250
        assert (
            await send(client, running, "complete", exercise_id=first_id, record=RECORD)
        ).status_code == 409
        clock.advance(500)
        done = await apply(client, second, "complete", exercise_id=second_id, record={})
        assert done["completion_percentage"] == 100
        assert done["status"] == "completed" and not done["running"]
        assert done["active_ms"] == 249_750
        assert done["current_id"] is None
        assert (await start(client, scheduled)).json() == done
        assert await status(client) == done


@pytest.mark.anyio
async def test_reorder_skip_and_early_finish_preserve_the_plan(tmp_path: Path) -> None:
    clock = Clock()
    async with running_app(tmp_path / "session.db", clock) as (client, service):
        saved = await seed(
            client, exercises=[exercise(name=f"Exercise {index}", minutes=5) for index in range(4)]
        )
        scheduled = mission(saved)
        first, second, third, fourth = (item["id"] for item in scheduled["exercises"])
        session = (await start(client, scheduled)).json()
        train(clock, service, session["id"], 8_000)
        session = await apply(client, session, "move", exercise_id=second, direction="up")
        path = f"/api/planner/sessions/{session['id']}/records/{first}"
        assert (await client.put(path, json=RECORD, headers=HEADERS)).status_code == 204
        session = await status(client)
        assert session["current_id"] == second
        assert session["exercises"][1]["active_ms"] == 8_000
        assert {key: session["exercises"][1][key] for key in RECORD} == RECORD
        session = await apply(client, session, "duration", exercise_id=second, minutes=40)
        assert session["exercises"][0]["planned_minutes"] == 40
        clock.advance(2_000)
        session = await apply(client, session, "complete", exercise_id=second, record={})
        assert session["current_id"] == first and session["running"]
        assert (
            await send(client, session, "duration", exercise_id=second, minutes=1)
        ).status_code == 409
        assert (
            await send(client, session, "duration", exercise_id=first, minutes=0)
        ).status_code == 422
        session = await apply(client, session, "skip", exercise_id=third, record={})
        assert session["current_id"] == first
        clock.advance(3_000)
        session = await apply(client, session, "skip", exercise_id=first)
        assert (
            next(row for row in session["exercises"] if row["exercise_id"] == first)["notes"]
            == RECORD["notes"]
        )
        assert session["current_id"] == fourth and session["running"]
        session = await apply(client, session, "finish", exercise_id=fourth, record=RECORD)
        assert session["status"] == "partial"
        assert (await client.put(path, json=RECORD, headers=HEADERS)).status_code == 409
        assert session["active_ms"] == 13_000
        assert session["planned_minutes"] == 20
        assert session["budget_minutes"] == 30
        assert session["completion_percentage"] == pytest.approx(100 * 5 / 30)
        assert [row["status"] for row in session["exercises"]] == [
            "completed",
            "skipped",
            "skipped",
            "unfinished",
        ]
        for key, value in RECORD.items():
            assert session["exercises"][3][key] == value
        assert (await client.get("/api/planner/plans")).json()[0] == saved


@pytest.mark.anyio
async def test_restart_recovers_checkpoint_without_downtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "session.db"
    clock = Clock()
    async with running_app(db, clock) as (client, service):
        saved = await seed(client)
        original = mission(saved)
        session = (await start(client, original)).json()
        clock.advance(2_500)
        session = await apply(
            client, session, "save", exercise_id=session["current_id"], record=RECORD
        )
        clock.advance(1_000)
        service.checkpoint()
        # Simulate hard termination by bypassing the graceful shutdown checkpoint.
        monkeypatch.setattr(service, "checkpoint", lambda *, pause=False: None)
        clock.advance(400)
        assert (await status(client))["active_ms"] == 3_900
        changed = (await client.get("/api/planner/plans")).json()[0]
        mission(changed)["exercises"][0]["instructions"] = "New revision"
        assert (await save(client, changed, saved)).is_success
    clock.advance(500_000)
    async with running_app(db, clock) as (client, _):
        restored = await status(client)
        assert restored["id"] == session["id"]
        assert restored["version_id"] == session["version_id"]
        assert restored["status"] == "in_progress"
        assert not restored["running"]
        assert restored["active_ms"] == 3_500
        assert restored["exercises"][0]["definition"]["instructions"] == ""
        assert restored["exercises"][0]["notes"] == RECORD["notes"]
        assert (await send(client, session, "resume")).status_code == 409
        await apply(client, restored, "resume")
        clock.advance(500)
    clock.advance(300_000)
    async with running_app(db, clock) as (client, _):
        restored = await status(client)
        assert restored["active_ms"] == 4_000 and not restored["running"]


@pytest.mark.anyio
async def test_only_one_unfinished_session_across_programs(tmp_path: Path) -> None:
    clock = Clock()
    async with running_app(tmp_path / "session.db", clock) as (client, _):
        original = await seed(client)
        first = (await start(client, mission(original))).json()
        assert (await save(client, original | {"status": "inactive"}, original)).is_success
        other = (await save(client, plan(name="Replacement plan"))).json()
        assert (await start(client, mission(other))).status_code == 409
        assert (await status(client))["id"] == first["id"]
        result = await apply(client, first, "finish", exercise_id=first["current_id"], record={})
        assert result["status"] == "partial" and result["completion_percentage"] == 0
        second = (await start(client, mission(other))).json()
        assert second["id"] != first["id"]
        assert (await start(client, mission(original))).json() == result
        assert (await status(client))["id"] == second["id"]

        newer = await apply(
            client, second, "finish", exercise_id=second["current_id"], record=RECORD
        )
        assert (
            await client.delete(f"{SESSIONS}/{first['id']}", headers=HEADERS)
        ).status_code == 204
        assert await status(client) == newer


@pytest.mark.anyio
@pytest.mark.parametrize("plan_change", ["keep", "delete", "replace"])
async def test_reset_finished_session_uses_current_mission(
    tmp_path: Path, plan_change: str
) -> None:
    clock = Clock()
    async with running_app(tmp_path / "session.db", clock) as (client, _):
        original = await seed(client)
        old_mission = mission(original)
        started = (await start(client, old_mission)).json()
        path = f"{SESSIONS}/{started['id']}"
        assert (await client.delete(path, headers=HEADERS)).status_code == 409
        clock.advance(2_000)
        finished = await apply(
            client, started, "complete", exercise_id=started["current_id"], record=RECORD
        )
        assert finished["status"] == "completed" and finished["active_ms"] == 2_000
        current = original
        if plan_change != "keep":
            changed = (await client.get("/api/planner/plans")).json()[0]
            bucket = changed["phases"][0]["weeks"][0]["missions"]
            bucket.clear()
            if plan_change == "replace":
                bucket.append(mission(plan(exercises=[exercise(name="Replacement")])))
            revised = await save(client, changed, original)
            assert revised.is_success, revised.text
            current = revised.json()

        assert (await client.delete(path)).status_code == 403
        assert (await client.delete(path, headers=HEADERS)).status_code == 204
        assert (await client.delete(path, headers=HEADERS)).status_code == 409
        assert await status(client) is None
        assert (await client.get("/api/planner/plans")).json() == [current]

        if plan_change != "keep":
            assert (await start(client, old_mission)).status_code == 409
        if plan_change == "delete":
            today = await client.get("/api/planner/today", params={"day": DAY})
            assert today.json()["mission"] is None
        else:
            restarted = (await start(client, mission(current))).json()
            assert restarted["id"] != started["id"]
            assert restarted["active_ms"] == 0
            assert restarted["exercises"][0]["result"] == ""
            assert restarted["exercises"][0]["notes"] == ""
            assert restarted["exercises"][0]["difficulty"] is None


@pytest.mark.anyio
async def test_reset_rolls_back_exercise_deletion_on_failure(tmp_path: Path) -> None:
    async with running_app(tmp_path / "session.db", Clock()) as (client, service):
        saved = await seed(client)
        session = (await start(client, mission(saved))).json()
        finished = await apply(
            client, session, "finish", exercise_id=session["current_id"], record=RECORD
        )
        with service.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TRIGGER reject_reset BEFORE DELETE ON training_session "
                "BEGIN SELECT RAISE(ABORT, 'test failure'); END"
            )
        path = f"{SESSIONS}/{session['id']}"
        assert (await client.delete(path, headers=HEADERS)).status_code == 503
        assert await status(client) == finished


@pytest.mark.anyio
async def test_disconnected_session_pauses_at_presence_deadline(tmp_path: Path) -> None:
    clock = Clock()
    async with running_app(tmp_path / "session.db", clock) as (client, service):
        saved = await seed(client)
        session = (await start(client, mission(saved))).json()
        session_id = UUID(session["id"])
        clock.advance(4_000)
        service.keep_alive(session_id)
        clock.advance(90_000)
        service.keep_alive(session_id)
        expired = await status(client)
        assert not expired["running"]
        assert expired["active_ms"] == 4_000 + PRESENCE_GRACE_MS
        service.checkpoint()
        paused = await status(client)
        assert paused["revision"] == session["revision"] + 1
        assert paused["active_ms"] == expired["active_ms"]
        assert (await apply(client, paused, "resume"))["running"]


@pytest.mark.anyio
async def test_migration_preserves_existing_program_and_creates_backup(tmp_path: Path) -> None:
    db = tmp_path / "session.db"
    clock = Clock()
    async with running_app(db, clock) as (client, _):
        await setup(client)
        previewed = await preview(client, import_fixture())
        assert previewed.is_success, previewed.text
        approved = await approve(client, previewed.json()["token"])
        assert approved.is_success, approved.text
        imported = approved.json()
        activated = await save(client, imported | {"status": "active"}, imported)
        assert activated.is_success, activated.text
        saved = activated.json()
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    engine = create_database_engine(db)
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0005_plan_import")
    finally:
        engine.dispose()
    async with running_app(db, clock) as (client, service):
        assert (await client.get("/api/planner/plans")).json()[0] == saved
        service.today = lambda: date.fromisoformat(mission(saved)["day"])
        assert (await start(client, mission(saved))).is_success
    backup = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0005_plan_import",
        )
        assert connection.execute("SELECT COUNT(*) FROM plan_import_receipt").fetchone() == (1,)
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT COUNT(*) FROM exercise_execution").fetchone() == (1,)


@pytest.mark.anyio
async def test_guided_progress_is_versioned_per_execution_and_survives_restart(
    tmp_path: Path,
) -> None:
    db = tmp_path / "session.db"
    clock = Clock()
    guided = exercise(minutes=1, guided_scenario="guided_practice")
    async with running_app(db, clock) as (client, service):
        saved = await seed(client, exercises=[guided, guided, guided, exercise(minutes=1)])
        scheduled = mission(saved)
        first, second, third, ordinary = (item["id"] for item in scheduled["exercises"])
        session = (await start(client, scheduled)).json()
        assert session["exercises"][0]["definition"]["guided_scenario"] == "guided_practice"
        base = session["exercises"][0]["guided_progress"]
        assert base == {
            "scenario": "guided_practice",
            "version": 1,
            "revision": 1,
            "step": "prepare",
            "notes": {},
        }
        assert session["exercises"][3]["guided_progress"] is None
        assert (await send(client, session, "complete", exercise_id=first)).status_code == 422

        path = f"{SESSIONS}/{session['id']}/records/"
        progress = base | {"step": "practice", "notes": {"prepare": "  Compare two moves.\n"}}
        record = RECORD | {"guided_progress": progress}
        train(clock, service, session["id"], 61_000)
        assert (await client.put(path + first, json=record, headers=HEADERS)).status_code == 204
        assert (await client.put(path + first, json=record, headers=HEADERS)).status_code == 204
        stale = record | {"guided_progress": progress | {"notes": {"prepare": "stale"}}}
        assert (await client.put(path + first, json=stale, headers=HEADERS)).status_code == 409
        invalid = record | {"guided_progress": progress | {"step": "unknown"}}
        assert (await client.put(path + first, json=invalid, headers=HEADERS)).status_code == 422
        assert (await client.put(path + ordinary, json=record, headers=HEADERS)).status_code == 422

        session = await status(client)
        assert session["active_ms"] == 61_000
        assert session["completion_percentage"] == 0
        assert session["exercises"][0]["guided_progress"] == progress | {"revision": 2}
        assert session["exercises"][1]["guided_progress"] == base
        session = await apply(client, session, "pause")
        session = await apply(client, session, "move", exercise_id=first, direction="down")
        assert session["current_id"] == second and not session["running"]
        session = await apply(client, session, "duration", exercise_id=first, minutes=2)
        assert session["exercises"][1]["guided_progress"] == progress | {"revision": 2}
        assert (await client.put(path + second, json=record, headers=HEADERS)).status_code == 204
        session = await apply(client, session, "skip", exercise_id=second)
        assert session["exercises"][0]["guided_progress"] == progress | {"revision": 2}
        assert session["current_id"] == first and session["running"]

    async with running_app(db, clock) as (client, _):
        session = await status(client)
        assert not session["running"]
        assert session["exercises"][1]["guided_progress"] == progress | {"revision": 2}
        assert session["exercises"][1]["notes"] == RECORD["notes"]
        final = progress | {"step": "reflect", "revision": 2}
        assert (
            await client.put(
                path + first, json=RECORD | {"guided_progress": final}, headers=HEADERS
            )
        ).status_code == 204
        session = await apply(client, session, "resume")
        after = await apply(client, session, "complete", exercise_id=first)
        assert (await send(client, session, "complete", exercise_id=first)).status_code == 409
        assert after["exercises"][1]["guided_progress"] == final | {"revision": 3}
        assert (await client.put(path + third, json=record, headers=HEADERS)).status_code == 204
        done = await apply(client, after, "finish", exercise_id=third)
        assert done["status"] == "partial"
        assert done["completion_percentage"] == pytest.approx(100 / 30)
        assert [row["status"] for row in done["exercises"]] == [
            "skipped",
            "completed",
            "unfinished",
            "unfinished",
        ]
        history = (await client.get(f"/api/planner/calendar/{DAY}")).json()["sessions"]
        assert history[0]["session"]["exercises"][2]["guided_progress"] == progress | {
            "revision": 2
        }


@pytest.mark.anyio
async def test_guided_migration_keeps_legacy_execution_records(tmp_path: Path) -> None:
    db = tmp_path / "session.db"
    clock = Clock()
    async with running_app(db, clock) as (client, _):
        saved = await seed(client)
        session = (await start(client, mission(saved))).json()
        completed = await apply(
            client, session, "complete", exercise_id=session["current_id"], record=RECORD
        )

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    engine = create_database_engine(db)
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0026_weakness_refresh")
            connection.exec_driver_sql(
                "UPDATE exercise_execution "
                "SET definition = json_remove(definition, '$.guided_scenario')"
            )
            connection.exec_driver_sql(
                "UPDATE scheduled_exercise "
                "SET definition = json_remove(definition, '$.guided_scenario')"
            )
    finally:
        engine.dispose()

    async with running_app(db, clock) as (client, _):
        assert await status(client) == completed
    with closing(sqlite3.connect(pre_update_snapshot(tmp_path))) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0026_weakness_refresh",
        )


@pytest.mark.anyio
async def test_guided_scenario_versions_define_step_order_and_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "session.db"
    clock = Clock()
    async with running_app(db, clock) as (client, _):
        saved = await seed(client, exercises=[exercise(guided_scenario="guided_practice")])
        scheduled = mission(saved)
        original = (await start(client, scheduled)).json()
        original_step_ids = ["prepare", "practice", "reflect"]
        assert [
            step["id"] for step in original["exercises"][0]["guided_steps"]
        ] == original_step_ids

        step_ids = ["inspect", "attempt", "check", "record"]
        monkeypatch.setitem(
            GUIDED_SCENARIOS["guided_practice"],
            2,
            tuple(
                GuidedStep(
                    id=step_id, title=step_id.title(), objective="Practice the task.", weight=1
                )
                for step_id in step_ids
            ),
        )
        assert (await status(client))["exercises"][0] == original["exercises"][0]
        await apply(client, original, "finish", exercise_id=original["current_id"])
        assert (
            await client.delete(f"{SESSIONS}/{original['id']}", headers=HEADERS)
        ).status_code == 204

        session = (await start(client, scheduled)).json()
        current = session["exercises"][0]
        assert [step["id"] for step in current["guided_steps"]] == step_ids
        progress = current["guided_progress"]
        assert (progress["version"], progress["step"]) == (2, "inspect")
        path = f"{SESSIONS}/{session['id']}/records/{current['exercise_id']}"

        def record(**fields: Any) -> dict[str, Any]:
            return {"guided_progress": progress | fields}

        for invalid in [record(step="reflect"), record(notes={"prepare": "Wrong version"})]:
            assert (await client.put(path, json=invalid, headers=HEADERS)).status_code == 422
        assert (
            await client.put(path, json=record(step="check"), headers=HEADERS)
        ).status_code == 204
        assert (
            await send(client, session, "complete", exercise_id=current["exercise_id"])
        ).status_code == 422

        notes = {step_id: step_id for step_id in step_ids}
        final = record(step="record", revision=2, notes=notes)
        assert (await client.put(path, json=final, headers=HEADERS)).status_code == 204
        done = await apply(client, session, "complete", exercise_id=current["exercise_id"])
        assert done["status"] == "completed"
        assert done["exercises"][0]["guided_progress"]["notes"] == notes
