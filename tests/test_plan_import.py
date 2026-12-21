import asyncio
import json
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
from test_planner import REST, exercise, mission, plan, save, setup

from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine
from backend.modules.planner.interchange import (
    MAX_FILE_BYTES,
    TrainingContext,
    TrainingContextV2,
    file_schemas,
    parse_plan,
)

ROOT = "/api/planner"
PLAN = PROJECT_ROOT / "schemas/examples/training-plan-v1.json"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def fixture() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(PLAN.read_bytes())
    return result


def items(data: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = data["phases"][0]["weeks"][0]["missions"][0]["exercises"]
    return result


async def preview(client: AsyncClient, data: object) -> Response:
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    return await client.post(f"{ROOT}/imports/preview", content=raw, headers=HEADERS)


async def approve(client: AsyncClient, token: str, selected: list[str] | None = None) -> Response:
    return await client.post(
        f"{ROOT}/imports/commit",
        json={"token": token, "confirmations": selected or []},
        headers=HEADERS,
    )


def test_committed_schemas_match_models_and_examples() -> None:
    for name, generated in file_schemas().items():
        assert json.loads((PROJECT_ROOT / "schemas" / name).read_bytes()) == generated
    assert parse_plan(PLAN.read_bytes()).rationale
    example = PLAN.with_name("training-context-v1.json").read_bytes()
    assert TrainingContext.model_validate_json(example).profile.rating is None
    upgraded = TrainingContextV2.model_validate_json(
        PLAN.with_name("training-context-v2.json").read_bytes()
    )
    assert upgraded.training_history and upgraded.game_performance.evidence


@pytest.mark.anyio
async def test_saved_context_eligibility_and_privacy(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        active = (await save(client, plan(rationale="Personal /home/demo/private"))).json()
        personal = await client.post(
            "/api/resources",
            json={
                "name": "Private notes",
                "description": "Notes at C:\\Users\\demo; token=hidden",
                "reference": "/tmp/confidential",
                "resource_type": "book",
                "availability": "available",
                "access_status": "no_access",
                "url": "https://example.com/course?chapter=2&access%5Ftoken=secret#private-fragment",
            },
            headers=HEADERS,
        )
        assert personal.status_code == 201
        result = await client.get(f"{ROOT}/training-context")
        assert result.status_code == 200
        assert "attachment; filename=" in result.headers["content-disposition"]
        data = TrainingContextV2.model_validate_json(result.content)
        assert data.training_history == []
        assert data.game_performance.status == "empty"
        assert data.game_performance.source_results is None
        assert data.game_performance.selected_cohort_results is None
        assert data.game_performance.weakness_observations is None
        assert data.analytical_provenance.selected_profile is None
        assert data.analytical_provenance.attained_depth is None
        assert data.game_performance.evidence == []
        # Every v1 field is still present and conforms to its original contract.
        original = {key: result.json()[key] for key in TrainingContext.model_fields}
        TrainingContext.model_validate(original | {"schema_version": 1})
        assert data.profile.rating is None
        assert data.schedule.weekly_budget_minutes == 60
        assert data.campaign and data.campaign.goal == "Practice endgames"
        assert data.active_plan and str(data.active_plan.id) == active["id"]
        assert data.active_plan.revision == active["revision"]
        assert data.active_plan.phases[0].name == "First phase"
        assert data.active_plan.campaign_id is None
        notes = next(item for item in data.resources if item.name == "Private notes")
        assert notes.url == "https://example.com/course?chapter=2"
        assert notes.reference is None
        puzzle = next(item for item in data.resources if item.name == "Lichess Puzzles")
        assert puzzle.url == "https://lichess.org/training"
        assert puzzle.reference is None
        assert {item.name: item.eligibility for item in data.resources} == {
            "Private notes": "blocked",
            "Lichess Practice": "allowed",
            "Lichess Puzzles": "allowed",
            "Chess.com Lessons": "confirmation_required",
            "Chess.com Puzzles": "confirmation_required",
            "ChessTempo": "confirmation_required",
            "Chessable": "confirmation_required",
        }
        assert all(template.eligibility == "allowed" for template in data.exercise_templates)
        assert all(
            word not in result.text
            for word in (
                "Planner test player",
                "display_name",
                "chess_com_username",
                "/home/demo",
                "/tmp/confidential",
                "hidden",
                "access_token",
                "access%5Ftoken",
                "secret",
                "private-fragment",
                "Users",
            )
        )


@pytest.mark.anyio
async def test_confirmation_is_per_assignment_and_concurrent_commit_is_idempotent(
    tmp_path: Path,
) -> None:
    db = tmp_path / "import.sqlite3"
    async with run_app(db) as client:
        await setup(client)
        active = (await save(client, plan())).json()
        context = (await client.get(f"{ROOT}/training-context")).json()
        unknown = next(item for item in context["resources"] if item["name"] == "Chess.com Puzzles")
        template = context["exercise_templates"][0]
        data = fixture()
        data["campaign_id"] = context["campaign"]["id"]
        current = items(data)[0]
        current.update(resource_id=unknown["id"], template_id=template["id"])
        items(data).append(current | {"name": "Second distinct exercise"})
        result = await preview(client, data)
        assert result.status_code == 200, result.text
        approved = result.json()
        assert len(approved["confirmations"]) == 2
        paths = [item["path"] for item in approved["confirmations"]]
        assert len(set(paths)) == 2
        assert len((await client.get(f"{ROOT}/plans")).json()) == 1
        assert (await approve(client, approved["token"], paths[:1])).status_code == 409
        assert (await approve(client, approved["token"], [paths[0], paths[0]])).status_code == 409
        first, retry = await asyncio.gather(
            approve(client, approved["token"], paths), approve(client, approved["token"], paths)
        )
        assert first.status_code == retry.status_code == 201, (first.text, retry.text)
        saved = first.json()
        assert saved == retry.json()
        assert (await approve(client, approved["token"], paths[:1])).status_code == 409
        assert saved["status"] == "inactive"
        assert saved["rationale"] == data["rationale"]
        assert [x["name"] for x in mission(saved)["exercises"]] == [
            current["name"],
            "Second distinct exercise",
        ]
        assert all(x["confirm_access"] for x in mission(saved)["exercises"])
        plans = (await client.get(f"{ROOT}/plans")).json()
        assert active in plans
        repeated = (await preview(client, data)).json()
        intentional = await approve(client, repeated["token"], paths)
        assert intentional.status_code == 201
        assert intentional.json()["id"] != saved["id"]

    async with run_app(db) as client:
        previous = await approve(client, approved["token"], paths)
        assert previous.status_code == 201
        assert previous.json()["id"] == saved["id"]


@pytest.mark.anyio
async def test_invalid_inputs_report_paths_and_never_create_plans(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        for raw in (
            b"{",
            b'{"a":1,"a":2}',
            b'{"a":{"b":1,"b":2}}',
            b"\xff",
            b'{"a":NaN}',
        ):
            response = await preview(client, raw)
            assert response.status_code == 422
            assert response.json()["detail"][0]["path"] == "/"
        assert (await preview(client, b"x" * (MAX_FILE_BYTES + 1))).status_code == 413
        for key, value in (
            ("schema_version", 2),
            ("schema_version", True),
            ("schema_version", 1.0),
            ("document_type", "other"),
            ("start_date", "2027-02-30"),
            ("id", "new"),
            ("campaign_id", "ae02909e-a8cb-4444-9d62-cd6186304163"),
        ):
            response = await preview(client, fixture() | {key: value})
            assert response.status_code == 422, response.text
            assert response.json()["detail"][0]["path"] == f"/{key}"
        for key, value in (
            ("minutes", 31),
            ("minutes", "12"),
            ("minutes", 1.0),
            ("minutes", 0),
            ("confirm_access", True),
            ("resource_id", "uuid"),
            ("resource_id", "ae02909e-a8cb-4444-9d62-cd6186304163"),
            ("template_id", "ae02909e-a8cb-4444-9d62-cd6186304163"),
        ):
            data = fixture()
            items(data)[0][key] = value
            response = await preview(client, data)
            assert response.status_code == 422, response.text
            assert response.json()["detail"][0]["path"].startswith("/phases/0/")
        data = fixture()
        mission_row = data["phases"][0]["weeks"][0]["missions"][0]
        mission_row["day"] = "2027-01-07"
        assert (await preview(client, data)).status_code == 422
        mission_row["adjusted_minutes"] = 20
        assert (await preview(client, data)).status_code == 422
        assert (await client.get(f"{ROOT}/plans")).json() == []


@pytest.mark.anyio
async def test_stale_preview_and_partial_write_rollback(tmp_path: Path) -> None:
    db = tmp_path / "import.sqlite3"
    async with run_app(db) as client:
        await setup(client)
        data = fixture()
        resource = next(
            row
            for row in (await client.get("/api/resources")).json()
            if row["name"] == "Lichess Puzzles"
        )
        items(data)[0]["resource_id"] = resource["id"]
        token = (await preview(client, data)).json()["token"]
        profile = (await client.get("/api/configuration")).json()["configuration"]
        profile["schedule"]["session_minutes"] = 25
        assert (await client.put("/api/configuration", json=profile, headers=HEADERS)).is_success
        assert (await approve(client, token)).status_code == 409
        token = (await preview(client, data)).json()["token"]
        assert (
            await client.post(
                f"/api/resources/{resource['id']}/archive",
                headers=HEADERS,
            )
        ).is_success
        assert (await approve(client, token)).status_code == 409
        assert (await preview(client, data)).status_code == 422
        token = (await preview(client, fixture())).json()["token"]
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.execute(
                "CREATE TRIGGER reject_import BEFORE INSERT ON scheduled_exercise "
                "BEGIN SELECT RAISE(ABORT, 'fixture rejection'); END"
            )
        assert (await approve(client, token)).status_code == 503
        assert (await client.get(f"{ROOT}/plans")).json() == []
        with closing(sqlite3.connect(db)) as connection, connection:
            assert connection.execute("SELECT COUNT(*) FROM plan_import_receipt").fetchone() == (0,)
            connection.execute("DROP TRIGGER reject_import")
        assert (await approve(client, token)).status_code == 201


@pytest.mark.anyio
async def test_moving_a_mission_revalidates_its_existing_resource(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        resource = next(
            row
            for row in (await client.get("/api/resources")).json()
            if row["name"] == "Lichess Puzzles"
        )
        saved = (await save(client, plan(exercises=[exercise(resource_id=resource["id"])]))).json()
        assert (
            await client.post(
                f"/api/resources/{resource['id']}/archive",
                headers=HEADERS,
            )
        ).is_success
        assert (await save(client, saved | {"objective": "Unchanged assignment"}, saved)).is_success
        latest = (await client.get(f"{ROOT}/plans")).json()[0]
        mission(latest)["day"] = "2026-12-11"
        result = await save(client, latest, latest)
        assert result.status_code == 422, result.text
        assert "archived or unavailable" in result.text


@pytest.mark.anyio
async def test_moving_a_mission_requires_destination_dated_override(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        saved = (await save(client, plan(REST, adjustment=30))).json()
        day = "2026-12-12"
        row = mission(saved)
        row["day"] = day
        for stale in (None, REST):
            row["adjustment_approved_for"] = stale
            response = await save(client, saved, saved)
            assert response.status_code == 422
            assert "destination date" in response.text
        row["adjustment_approved_for"] = day
        result = await save(client, saved, saved)
        assert result.status_code == 200, result.text
        assert mission(result.json())["adjusted_minutes"] == 30
        assert "adjustment_approved_for" not in mission(result.json())


@pytest.mark.anyio
async def test_referenced_campaign_and_template_are_rechecked(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        context = (await client.get(f"{ROOT}/training-context")).json()
        data = fixture() | {"campaign_id": context["campaign"]["id"]}
        template = context["exercise_templates"][0]
        items(data)[0]["template_id"] = template["id"]
        token = (await preview(client, data)).json()["token"]
        profile = (await client.get("/api/configuration")).json()["configuration"]
        profile["campaign"]["goal"] = "Updated campaign"
        assert (await client.put("/api/configuration", json=profile, headers=HEADERS)).is_success
        assert (await approve(client, token)).status_code == 409
        token = (await preview(client, data)).json()["token"]
        response = await client.post(
            f"{ROOT}/templates/{template['id']}/archive?revision={template['revision']}",
            headers=HEADERS,
        )
        assert response.status_code == 204
        assert (await approve(client, token)).status_code == 409
        assert (await preview(client, data)).status_code == 422


@pytest.mark.anyio
async def test_import_migration_preserves_existing_plan(tmp_path: Path) -> None:
    db = tmp_path / "import.sqlite3"
    async with run_app(db) as client:
        await setup(client)
        previous = (await save(client, plan())).json()
    engine = create_database_engine(db)
    try:
        with engine.begin() as connection:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.downgrade(config, "0004_planner")
    finally:
        engine.dispose()

    async with run_app(db) as client:
        assert (await client.get(f"{ROOT}/plans")).json() == [previous]
    backup = pre_update_snapshot(tmp_path)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0004_planner",
        )
        assert connection.execute("SELECT name FROM training_plan_version").fetchone() == (
            previous["name"],
        )


@pytest.mark.anyio
async def test_context_retains_the_active_plans_own_campaign(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        context = (await client.get(f"{ROOT}/training-context")).json()
        campaign_id = context["campaign"]["id"]
        assert (await save(client, plan(campaign_id=campaign_id))).is_success
        configuration = (await client.get("/api/configuration")).json()["configuration"]
        response = await client.put(
            "/api/configuration", json=configuration | {"campaign": None}, headers=HEADERS
        )
        assert response.is_success
        exported = (await client.get(f"{ROOT}/training-context")).json()
        assert exported["campaign"] is None
        assert exported["active_plan"]["campaign_id"] == campaign_id


@pytest.mark.anyio
async def test_context_preserves_material_references_while_redacting_secrets(
    tmp_path: Path,
) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        resource = await client.post(
            "/api/resources",
            json={
                "name": "Endgame manual",
                "resource_type": "book",
                "reference": (
                    "Endgame Manual, chapter 4; ./notes/private.pgn; "
                    "'/Users/Example User/secret.pdf'; "
                    "https://user:password@example.com/watch?v=public123&key=secret#credential; "
                    "refresh_token=private"
                ),
            },
            headers=HEADERS,
        )
        assert resource.is_success
        data = (await client.get(f"{ROOT}/training-context")).json()
        manual = next(item for item in data["resources"] if item["id"] == resource.json()["id"])
        reference = manual["reference"]
        assert "Endgame Manual, chapter 4" in reference
        assert "https://example.com/watch?v=public123" in reference
        for secret in ("user:", "password", "private", "Example User", "secret", "credential"):
            assert secret not in reference
        assert manual["url"] is None


@pytest.mark.anyio
async def test_moving_a_confirmed_unknown_resource_requires_the_new_date(tmp_path: Path) -> None:
    async with run_app(tmp_path / "import.sqlite3") as client:
        await setup(client)
        resources = (await client.get("/api/resources")).json()
        unknown = next(item for item in resources if item["name"] == "Chess.com Puzzles")
        created = await save(
            client, plan(exercises=[exercise(resource_id=unknown["id"], confirm_access=True)])
        )
        assert created.is_success
        saved = created.json()
        unchanged = await save(client, saved | {"objective": "Edited objective"}, saved)
        assert unchanged.is_success
        saved = unchanged.json()
        original = mission(saved)
        destination = "2026-12-11"
        original["day"] = destination
        assignment = original["exercises"][0]
        for stale_date in (None, "2026-12-09"):
            assignment["access_confirmed_for"] = stale_date
            rejected = await save(client, saved, saved)
            assert rejected.status_code == 422
            assert "Confirm access to Chess.com Puzzles for the destination date" in rejected.text
        assignment["access_confirmed_for"] = destination
        accepted = await save(client, saved, saved)
        assert accepted.is_success, accepted.text
        persisted = mission(accepted.json())["exercises"][0]
        assert persisted["confirm_access"] is True
        assert "access_confirmed_for" not in persisted
