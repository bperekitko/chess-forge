from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from test_calendar import ROOT, detail, outcome
from test_configuration import HEADERS
from test_planner import DAY, exercise, mission, plan, save, setup
from test_session import Clock, apply, running_app, start, train

from backend.modules.calendar.dashboard import monday
from backend.modules.session.service import TrainingSessions


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def local_clock(service: TrainingSessions, first: str) -> Callable[[str], None]:
    today = date.fromisoformat(first)
    service.today = service.planner.calendar_today = lambda: today

    def change(value: str) -> None:
        nonlocal today
        today = date.fromisoformat(value)

    return change


def program(days: list[str], start_on: str, end_on: str, **fields: Any) -> dict[str, Any]:
    weeks: dict[str, list[Any]] = {}
    for value in days:
        week = monday(date.fromisoformat(value)).isoformat()
        weeks.setdefault(week, []).append(
            mission(plan(day=value, exercises=[exercise(name="First"), exercise(name="Second")]))
        )
    phase = {
        "name": "Dashboard training",
        "starts_on": start_on,
        "ends_on": end_on,
        "weeks": [{"starts_on": week, "missions": items} for week, items in weeks.items()],
    }
    return plan(starts_on=start_on, ends_on=end_on, phases=[phase], **fields)


async def overview(client: AsyncClient) -> Any:
    response = await client.get(f"{ROOT}/dashboard")
    assert response.is_success, response.text
    return response.json()


async def record(client: AsyncClient, day: str, *statuses: str) -> Any:
    scheduled = await detail(client, day)
    response = await client.post(
        f"{ROOT}/{day}/manual",
        headers=HEADERS,
        json={
            "revision": 0,
            "mission_id": scheduled["mission"]["id"],
            "version_id": scheduled["version_id"],
            "exercises": [
                outcome(exercise["id"], status=status)
                for exercise, status in zip(
                    scheduled["mission"]["exercises"], statuses, strict=True
                )
            ],
        },
    )
    assert response.is_success, response.text
    return response.json()


async def move(client: AsyncClient, source: str, destination: str) -> None:
    scheduled = await detail(client, source)
    response = await client.post(
        f"{ROOT}/{source}/reschedule",
        headers=HEADERS,
        json={
            "version_id": scheduled["version_id"],
            "destination": destination,
            "adjusted_minutes": 30,
        },
    )
    assert response.is_success, response.text


@pytest.mark.anyio
async def test_empty_dashboard_and_calendar_boundaries(tmp_path: Path) -> None:
    async with running_app(tmp_path / "dashboard.db", Clock()) as (client, service):
        day = local_clock(service, "2024-12-31")
        data = await overview(client)
        assert data["today"] == "2024-12-31"
        assert data["current_streak"] == data["longest_streak"] == data["perfect_weeks"] == 0
        assert data["active_ms"] == data["lifetime_sessions"] == 0
        assert data["week"] == data["month"] == {"scheduled": 0, "completed": 0}
        assert len(data["year_days"]) == 366
        assert data["year_days"][59] == {"day": "2024-02-29", "state": "rest"}
        day("2025-01-01")
        next_year = await overview(client)
        assert next_year["week_days"] == data["week_days"]
        assert len(next_year["year_days"]) == 365
        assert next_year["year_days"][0]["day"] == "2025-01-01"


@pytest.mark.anyio
async def test_streak_thresholds_manual_corrections_and_week_statistics(tmp_path: Path) -> None:
    async with running_app(tmp_path / "dashboard.db", Clock()) as (client, service):
        change_day = local_clock(service, DAY)
        await setup(client)
        days = [DAY, "2026-12-11", "2026-12-16", "2026-12-18"]
        created = await save(client, program(days, "2026-12-07", "2026-12-20"))
        assert created.is_success, created.text
        change_day("2026-12-12")
        await record(client, DAY, "completed", "completed")
        partial = await record(client, days[1], "completed", "skipped")
        assert partial["after"]["completion_percentage"] == 50
        on_weekend = await overview(client)
        assert on_weekend["current_streak"] == on_weekend["longest_streak"] == 1
        assert on_weekend["week"] == on_weekend["month"] == {"scheduled": 2, "completed": 1}
        assert on_weekend["week_credited_minutes"] == 45
        assert on_weekend["week_budget_minutes"] == 60
        assert on_weekend["lifetime_sessions"] == 2
        assert on_weekend["active_ms"] == 32_000
        assert on_weekend["perfect_weeks"] == 0

        change_day(days[2])
        unfinished = await overview(client)
        assert unfinished["current_streak"] == 1
        assert unfinished["week"] == {"scheduled": 2, "completed": 0}
        assert unfinished["month"] == {"scheduled": 3, "completed": 1}
        change_day("2026-12-17")
        assert (await overview(client))["current_streak"] == 0
        await record(client, days[2], "completed", "completed")
        assert (await overview(client))["current_streak"] == 2

        correction_path = f"{ROOT}/sessions/{partial['after']['id']}/corrections"
        exercises = partial["after"]["exercises"]
        edited = await client.post(
            correction_path,
            headers=HEADERS,
            json={
                "revision": partial["id"],
                "exercises": [
                    outcome(ex["exercise_id"], status="skipped", active_ms=1_000)
                    for ex in exercises
                ],
            },
        )
        assert edited.is_success, edited.text
        reduced = await overview(client)
        assert reduced["current_streak"] == reduced["longest_streak"] == 1
        assert reduced["active_ms"] == 34_000
        fixed = await client.post(
            correction_path,
            headers=HEADERS,
            json={
                "revision": edited.json()["id"],
                "exercises": [outcome(ex["exercise_id"]) for ex in exercises],
            },
        )
        assert fixed.is_success, fixed.text
        corrected = await overview(client)
        assert corrected["current_streak"] == corrected["longest_streak"] == 3
        assert corrected["perfect_weeks"] == 1


@pytest.mark.anyio
@pytest.mark.parametrize("final_day", ["2027-01-02", "2027-01-04"])
async def test_repeated_moves_across_year_and_week_boundaries(
    tmp_path: Path, final_day: str
) -> None:
    clock = Clock()
    async with running_app(tmp_path / "dashboard.db", clock) as (client, service):
        change_day = local_clock(service, "2026-12-23")
        await setup(client)
        earlier = "2026-12-23"
        original = "2026-12-30"
        first_destination = "2027-01-01"
        created = await save(client, program([earlier, original], "2026-12-21", "2027-01-10"))
        assert created.is_success, created.text
        change_day("2026-12-24")
        await record(client, earlier, "completed", "completed")
        change_day(first_destination)
        await move(client, original, first_destination)
        pending = await overview(client)
        assert pending["current_streak"] == 1
        assert pending["week"] == pending["month"] == {"scheduled": 1, "completed": 0}
        await move(client, first_destination, final_day)
        cross_week = final_day == "2027-01-04"
        moved = await overview(client)
        assert moved["current_streak"] == (0 if cross_week else 1)
        assert moved["week"] == {"scheduled": 0 if cross_week else 1, "completed": 0}
        change_day(final_day)
        at_deadline = await overview(client)
        assert at_deadline["current_streak"] == (0 if cross_week else 1)
        scheduled = await detail(client, final_day)
        started = await start(client, scheduled["mission"])
        assert started.is_success, started.text
        active = started.json()
        train(clock, service, active["id"], 2_500)
        paused = await apply(client, active, "pause")
        clock.advance(40_000)
        resumed = await apply(client, paused, "resume")
        first = await apply(client, resumed, "complete", exercise_id=active["current_id"])
        await apply(client, first, "complete", exercise_id=first["current_id"])
        completed = await overview(client)
        assert completed["current_streak"] == (1 if cross_week else 2)
        assert completed["week"] == completed["month"] == {"scheduled": 1, "completed": 1}
        assert completed["active_ms"] == 18_500
        change_day("2027-01-05")
        reset = await client.delete(f"/api/planner/sessions/{active['id']}", headers=HEADERS)
        assert reset.is_success, reset.text
        missed = await overview(client)
        assert missed["current_streak"] == 0
        assert missed["longest_streak"] == 1
        assert missed["lifetime_sessions"] == 1
        assert missed["perfect_weeks"] == 1


@pytest.mark.anyio
async def test_multiple_sessions_replaced_program_and_campaign_count_once(tmp_path: Path) -> None:
    async with running_app(tmp_path / "dashboard.db", Clock()) as (client, service):
        change_day = local_clock(service, DAY)
        await setup(client)
        original = (await save(client, plan())).json()
        first = (await start(client, mission(original))).json()
        await apply(client, first, "complete", exercise_id=first["current_id"])
        assert (await save(client, original | {"status": "inactive"}, original)).is_success
        rest = await overview(client)
        assert rest["current_streak"] == rest["lifetime_sessions"] == 1
        assert rest["week"]["scheduled"] == 0
        configuration = (await client.get("/api/configuration")).json()["configuration"]
        changed = await client.put(
            "/api/configuration",
            json=configuration | {"campaign": configuration["campaign"] | {"goal": "New campaign"}},
            headers=HEADERS,
        )
        assert changed.is_success, changed.text
        replacement = (await save(client, plan(name="New program"))).json()
        assert (await overview(client))["week"] == {"scheduled": 1, "completed": 0}
        second = (await start(client, mission(replacement))).json()
        await apply(client, second, "complete", exercise_id=second["current_id"])
        data = await overview(client)
        assert data["current_streak"] == data["longest_streak"] == 1
        assert data["lifetime_sessions"] == 2
        assert data["week"] == {"scheduled": 1, "completed": 1}
        change_day("2026-12-14")
        assert (await overview(client))["current_streak"] == 1
