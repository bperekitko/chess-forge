import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile, ZipInfo

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import event
from test_configuration import HEADERS, run_app
from test_games import profile_id, sample_game
from test_planner import mission
from test_session import Clock, apply, running_app, seed, start

from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.backup import service as backup_module
from backend.modules.backup.archive import (
    DATABASE_ENTRY,
    MANIFEST_ENTRY,
    BackupError,
    copy_database,
    read_archive,
)
from backend.modules.backup.service import BackupService, Policy
from backend.modules.games.store import GameStore

ROOT = "/api/backups"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def manual(client: AsyncClient) -> Any:
    response = await client.post(ROOT, headers=HEADERS)
    assert response.status_code == 201, response.text
    return response.json()


async def preview(client: AsyncClient, identity: str) -> Any:
    response = await client.post(f"{ROOT}/{identity}/preview", headers=HEADERS)
    assert response.is_success, response.text
    return response.json()


async def confirm(client: AsyncClient, token: str) -> Response:
    return await client.post(f"{ROOT}/restore", json={"token": token}, headers=HEADERS)


async def backup_status(client: AsyncClient) -> Any:
    response = await client.get(ROOT)
    assert response.is_success, response.text
    return response.json()


async def upload(client: AsyncClient, data: bytes) -> Response:
    return await client.post(
        f"{ROOT}/preview", content=data, headers=HEADERS | {"Content-Type": "application/zip"}
    )


def test_sqlite_snapshot_and_scheduled_period_retention(tmp_path: Path) -> None:
    db = tmp_path / "live.db"
    engine = create_database_engine(db)
    try:
        migrate_database(engine, db)
        moment = datetime(2026, 12, 31, 12, tzinfo=UTC)
        service = BackupService(db, now=lambda: moment)
        service.configure(
            str(service.default_location),
            Policy(daily_keep=1, weekly_keep=1, monthly_keep=1),
        )
        with engine.connect() as reader:
            reader.exec_driver_sql("SELECT * FROM user_profile").all()
            with engine.begin() as writer:
                writer.exec_driver_sql("CREATE TABLE example (name TEXT)")
                writer.exec_driver_sql("INSERT INTO example VALUES ('committed in WAL')")
            first_manual = service.create("manual")
            with engine.begin() as writer:
                writer.exec_driver_sql("INSERT INTO example VALUES ('later')")
                stage = tmp_path / "snapshot.db"
                read_archive(service.location / first_manual.filename, stage)
                with closing(sqlite3.connect(stage)) as connection:
                    assert connection.execute("SELECT * FROM example").fetchall() == [
                        ("committed in WAL",),
                    ]
        unrelated = service.location / "personal.zip"
        unrelated.write_bytes(b"untouched")
        service.scheduled()
        again = BackupService(db, now=lambda: moment)
        again.scheduled()
        assert len(again.status().backups) == 4
        moment += timedelta(days=1)
        again.scheduled()
        period_backups = again.status().backups
        assert len(period_backups) == 4
        assert {item.manifest.type for item in period_backups} == {
            "manual",
            "daily",
            "weekly",
            "monthly",
        }
        assert (
            next(
                item for item in period_backups if item.manifest.type == "weekly"
            ).manifest.created_at.day
            == 31
        )
        moment += timedelta(days=3)
        again.scheduled()
        assert (
            next(
                item for item in again.status().backups if item.manifest.type == "weekly"
            ).manifest.created_at.day
            == 4
        )
        assert unrelated.read_bytes() == b"untouched"
        assert (again.location / first_manual.filename).is_file()
    finally:
        engine.dispose()


def test_scheduled_storage_failure_is_reported_in_backup_status(tmp_path: Path) -> None:
    database = tmp_path / "live.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        location = tmp_path / "external"
        location.mkdir()
        service = BackupService(database)
        service.configure(str(location), Policy())
        location.rename(tmp_path / "disconnected")
        service.scheduled()
        assert "schedule" in service.status().errors
        assert "unavailable" in service.status().errors["schedule"]
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_location_changes_and_unavailable_storage(tmp_path: Path) -> None:
    target = tmp_path / "external"
    target.mkdir()
    async with run_app(tmp_path / "db") as client:
        prior = await manual(client)
        current = await backup_status(client)
        response = await client.put(
            f"{ROOT}/settings",
            headers=HEADERS,
            json={"location": str(target), "policy": current["policy"]},
        )
        assert response.is_success, response.text
        assert response.json()["location"] == str(target)
        await manual(client)
        unavailable = tmp_path / "disconnected"
        target.rename(unavailable)
        failed = await client.post(ROOT, headers=HEADERS)
        assert failed.status_code == 422
        summary = await backup_status(client)
        assert summary["used_bytes"] is None
        assert "location" in summary["errors"] and "manual" in summary["errors"]
        assert list(unavailable.glob("chessforge-manual-*.zip"))
        assert (
            tmp_path / "backups" / f"chessforge-manual-{prior['id'].replace('-', '')}.zip"
        ).is_file()
        refused = await client.put(
            f"{ROOT}/settings",
            headers=HEADERS,
            json={"location": str(tmp_path / "missing"), "policy": current["policy"]},
        )
        assert refused.status_code == 503
        assert (await backup_status(client))["location"] == str(target)


@pytest.mark.anyio
@pytest.mark.parametrize("dashboard", [False, True])
async def test_restore_round_trip_and_export_as_json(tmp_path: Path, dashboard: bool) -> None:
    async with running_app(tmp_path / "live.db", Clock()) as (client, sessions):
        saved = await seed(client)
        opened = await start(client, mission(saved))
        active = opened.json()
        finished = await apply(
            client,
            active,
            "complete",
            exercise_id=active["current_id"],
            record={"notes": "From backup"},
        )
        before = (await client.get("/api/configuration")).json()["configuration"]
        engine = sessions.planner.engine
        game = sample_game(profile_id(engine))
        GameStore(engine).create(game)
        performance = "/api/analysis/performance"
        params = {"dashboard": "true"} if dashboard else {}
        snapshot_report = (await client.get(performance, params=params)).raise_for_status().json()
        assert snapshot_report["current"]["population"] == 1
        backup = await manual(client)
        exported = await client.get(f"{ROOT}/export")
        assert "attachment" in exported.headers["content-disposition"]
        payload = exported.json()
        assert payload["format"] == "chessforge-data-export" and payload["version"] == 1
        tables = payload["tables"]
        assert {
            "training_session",
            "exercise_execution",
            "session_history_change",
            "resource",
            "campaign",
            "training_plan",
            "exercise_template",
        } <= set(tables)
        assert tables["exercise_execution"][0]["notes"] == "From backup"
        assert tables["training_session"][0]["id"] == tables["exercise_execution"][0]["session_id"]
        ledger = tables["analytics_revision"]
        revisions = {row["game_id"]: row["revision"] for row in ledger}
        assert revisions[""] == revisions[game.id.hex] > 0
        changed_game = await client.patch(
            f"/api/games/{game.id}/diagnostics", headers=HEADERS, json={"included": False}
        )
        assert changed_game.status_code == 204
        changed_game = await client.patch(
            f"/api/games/{game.id}/diagnostics", headers=HEADERS, json={"included": True}
        )
        assert changed_game.status_code == 204
        newer = (await client.get(performance, params=params)).raise_for_status().json()
        assert newer["manifest_id"] != snapshot_report["manifest_id"]
        old_evidence = f"{performance}/evidence/{newer['manifest_id']}/{game.id}"
        assert (await client.get(old_evidence)).is_success
        changed = await client.put(
            "/api/configuration",
            headers=HEADERS,
            json=before | {"profile": before["profile"] | {"display_name": "Later edit"}},
        )
        assert changed.is_success, changed.text
        simulation = await preview(client, backup["id"])
        assert simulation["manifest"]["id"] == backup["id"]
        assert (await client.get("/api/configuration")).json()["configuration"]["profile"][
            "display_name"
        ] == "Later edit"
        blocked = await confirm(client, str(uuid4()))
        assert blocked.status_code == 422
        restored = await confirm(client, simulation["token"])
        assert restored.status_code == 204, restored.text
        assert (await client.get(old_evidence)).status_code == 409
        fresh = await client.get(performance, params=params)
        assert fresh.headers["x-performance-cache"] == "miss"
        restored_report = fresh.json()
        assert restored_report["current"] == snapshot_report["current"]
        if dashboard:
            assert restored_report["source_results"] == snapshot_report["source_results"]
            assert restored_report["source_results"]["current"]["population"] == 1
            evidence = f"{performance}/evidence/{restored_report['manifest_id']}/{game.id}"
            assert (await client.get(evidence)).is_success
        warm = await client.get(performance, params=params)
        assert warm.headers["x-performance-cache"] == "hit"
        restored_export = (await client.get(f"{ROOT}/export")).raise_for_status().json()
        assert restored_export["tables"]["analytics_revision"] == ledger
        assert (await client.get("/api/configuration")).json()["configuration"] == before
        assert (
            await client.get("/api/planner/sessions", params={"day": finished["day"]})
        ).json() == finished
        status = await backup_status(client)
        assert status["latest_success"]["type"] == "pre-restore"
        assert (await confirm(client, simulation["token"])).status_code == 422


def test_restore_rejects_missing_analytics_revision_counter(tmp_path: Path) -> None:
    database = tmp_path / "invalid-ledger.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        backups = BackupService(database)
        with engine.begin() as writer:
            writer.exec_driver_sql("DELETE FROM analytics_revision WHERE game_id = ''")
        invalid = backups.create("manual")
        with engine.begin() as writer:
            writer.exec_driver_sql("INSERT INTO analytics_revision VALUES ('', 0)")
        with pytest.raises(BackupError, match="analytics revision counter"):
            backups.prepare(backups.listed(invalid.id), lambda _: None)
        tables = backups.export(engine)["tables"]
        assert isinstance(tables, dict)
        assert tables["analytics_revision"] == [{"game_id": "", "revision": 0}]
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_backup_listing_rejects_archive_with_invalid_database_checksum(
    tmp_path: Path,
) -> None:
    async with run_app(tmp_path / "live.db") as client:
        created = await manual(client)
        before = await backup_status(client)
        assert any(entry["manifest"]["id"] == created["id"] for entry in before["backups"])
        identity = created["id"].replace("-", "")
        archive_path = tmp_path / "backups" / f"chessforge-manual-{identity}.zip"
        with ZipFile(archive_path) as source:
            manifest = source.read(MANIFEST_ENTRY)
        with ZipFile(archive_path, "w") as archive:
            archive.writestr(MANIFEST_ENTRY, manifest)
            archive.writestr(DATABASE_ENTRY, b"corrupted database contents")

        status = await backup_status(client)
        assert all(entry["manifest"]["id"] != created["id"] for entry in status["backups"])
        assert "archives" in status["errors"]


def test_archive_validation_cache_rechecks_changed_files(
    tmp_path: Path,
) -> None:
    database = tmp_path / "live.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        service = BackupService(database)
        manifest = service.create("manual")
        path = service.location / manifest.filename
        assert service.status().backups
        cached = service.archive_validation[path]
        assert service.status().backups
        assert service.archive_validation[path] is cached

        path.touch()
        assert service.status().backups
        assert service.archive_validation[path][0] != cached[0]
    finally:
        engine.dispose()


def test_json_export_opens_explicit_read_snapshot(tmp_path: Path) -> None:
    database = tmp_path / "live.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        service = BackupService(database)
        snapshot_states: list[bool] = []

        def capture(connection: Any, _cursor: Any, _statement: str, *_: Any) -> None:
            driver_connection = connection.connection.driver_connection
            snapshot_states.append(driver_connection.in_transaction)

        event.listen(engine, "before_cursor_execute", capture)
        try:
            exported = service.export(engine)
        finally:
            event.remove(engine, "before_cursor_execute", capture)

        assert exported["format"] == "chessforge-data-export"
        assert snapshot_states and all(snapshot_states)
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_restore_older_schema_and_reject_newer_or_invalid_archives(tmp_path: Path) -> None:
    old_dir = tmp_path / "old"
    old_dir.mkdir()
    old_db = old_dir / "db"
    engine = create_database_engine(old_db)
    try:
        migrate_database(engine, old_db, revision="0001_foundation")
    finally:
        engine.dispose()
    old_service = BackupService(old_db)
    manifest = old_service.create("manual")
    older = old_service.location / manifest.filename
    async with run_app(tmp_path / "live.db") as client:
        staged = await upload(client, older.read_bytes())
        assert staged.is_success, staged.text
        assert staged.json()["manifest"]["schema_revision"] == "0001_foundation"
        restored = await confirm(client, staged.json()["token"])
        assert restored.status_code == 204, restored.text
        assert len((await client.get("/api/resources")).json()) == 6

        with ZipFile(older) as valid:
            database = valid.read(DATABASE_ENTRY)
            raw = json.loads(valid.read(MANIFEST_ENTRY))
        bad_file = tmp_path / "bad.zip"
        for corrupted, sqlite_data, filename in [
            (raw | {"checksums": {DATABASE_ENTRY: "0" * 64}}, database, DATABASE_ENTRY),
            (raw | {"application_version": "9.0.0"}, database, DATABASE_ENTRY),
            (raw, database, "../../outside.sqlite3"),
            (raw, b"not a database", DATABASE_ENTRY),
            (raw | {"version": 2}, database, DATABASE_ENTRY),
        ]:
            with ZipFile(bad_file, "w") as archive:
                archive.writestr(MANIFEST_ENTRY, json.dumps(corrupted))
                archive.writestr(filename, sqlite_data)
            assert (await upload(client, bad_file.read_bytes())).status_code == 422

        symlink = ZipInfo(DATABASE_ENTRY)
        symlink.create_system = 3
        symlink.external_attr = 0o120777 << 16
        with ZipFile(bad_file, "w") as archive:
            archive.writestr(MANIFEST_ENTRY, json.dumps(raw))
            archive.writestr(symlink, database)
        assert (await upload(client, bad_file.read_bytes())).status_code == 422
        assert (await upload(client, b"not ZIP")).status_code == 422
        assert not (tmp_path / "outside.sqlite3").exists()
        with closing(sqlite3.connect(old_db)) as connection:
            connection.execute("UPDATE alembic_version SET version_num = '9999_future'")
            connection.commit()
        newer = old_service.create("manual")
        response = await upload(client, (old_service.location / newer.filename).read_bytes())
        assert response.status_code == 422 and "schema revision" in response.text


@pytest.mark.anyio
async def test_active_session_and_failed_restore_preserve_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "live.db"
    async with running_app(database, Clock()) as (client, _):
        saved = await seed(client)
        backup = await manual(client)
        simulation = await preview(client, backup["id"])
        active = (await start(client, mission(saved))).json()
        refused = await confirm(client, simulation["token"])
        assert refused.status_code == 422 and "current training session" in refused.text
        await apply(client, active, "complete", exercise_id=active["current_id"])
        original = copy_database

        def fail_only_at_replacement(
            source: Path, destination: Path, *, standalone: bool = False
        ) -> None:
            if destination != database:
                original(source, destination, standalone=standalone)
                return

            def interrupt(_status: int, remaining: int, _total: int) -> None:
                assert remaining > 0
                raise OSError("Simulated interruption during the destination transaction")

            with (
                closing(sqlite3.connect(source)) as staged,
                closing(sqlite3.connect(destination)) as output,
            ):
                staged.backup(output, pages=1, progress=interrupt)

        monkeypatch.setattr(backup_module, "copy_database", fail_only_at_replacement)
        failed = await confirm(client, simulation["token"])
        assert failed.status_code == 503
        assert (await client.get("/api/planner/sessions", params={"day": active["day"]})).json()[
            "status"
        ] == "completed"
        summary = await backup_status(client)
        assert summary["latest_success"]["type"] == "pre-restore"
        monkeypatch.setattr(backup_module, "copy_database", original)
        assert (await confirm(client, simulation["token"])).status_code == 204


@pytest.mark.anyio
async def test_restore_gate_drains_existing_work_and_blocks_new_writes() -> None:
    gate = RestoreGate()
    started = asyncio.Event()
    release = asyncio.Event()

    async def writer() -> None:
        async with gate.enter() as granted:
            assert granted
            started.set()
            await release.wait()

    async def restore() -> None:
        async with gate.enter(exclusive=True) as granted:
            assert granted and release.is_set()

    existing = asyncio.create_task(writer())
    await started.wait()
    next_restore = asyncio.create_task(restore())
    await asyncio.sleep(0)
    assert not next_restore.done()
    async with gate.enter() as granted:
        assert not granted
    release.set()
    await existing
    await next_restore
    async with gate.enter() as granted:
        assert granted


def test_failed_backup_does_not_apply_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "live.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        service = BackupService(database)
        service.configure(str(service.default_location), Policy(daily_keep=1))
        first = service.create("daily")

        def fail(*args: object, **kwargs: object) -> None:
            raise OSError("No space left on device")

        monkeypatch.setattr(backup_module, "write_archive", fail)
        with pytest.raises(OSError, match="No space"):
            service.create("daily")
        assert (service.location / first.filename).exists()
        assert len(service.status().backups) == 1
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_oversized_database_entry_and_corrupt_preferences(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.modules.backup import archive as archive_module

    db = tmp_path / "live.db"
    async with run_app(db) as client:
        created = await manual(client)
        identity = created["id"].replace("-", "")
        payload = (tmp_path / "backups" / f"chessforge-manual-{identity}.zip").read_bytes()
        with monkeypatch.context() as cap:
            cap.setattr(archive_module, "MAX_DATABASE", 1024)
            oversized = await upload(client, payload)
            assert oversized.status_code == 422 and "supported size" in oversized.text

    preferences = tmp_path / "backup-settings.json"
    preferences.write_text("invalid JSON")
    async with run_app(db) as client:
        assert (await client.get("/api/health")).is_success
        assert "settings" in (await backup_status(client))["errors"]
        assert (await client.post(ROOT, headers=HEADERS)).status_code == 422
        assert preferences.read_text() == "invalid JSON"
        result = await client.put(
            f"{ROOT}/settings",
            headers=HEADERS,
            json={"location": str(tmp_path / "backups"), "policy": Policy().model_dump()},
        )
        assert result.is_success, result.text
        await manual(client)
