import asyncio
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient
from test_analysis_data import add_profile, position, spec
from test_games import profile_id, sample_game

from backend.app import create_app
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.analysis.models import EngineConfiguration, EvidenceBatch, RunSpec
from backend.modules.analysis.queue import Job, Queue, RequestSpec, Step
from backend.modules.analysis.store import AnalysisError, AnalysisStore
from backend.modules.analysis.worker import Worker
from backend.modules.backup.service import BackupService
from backend.modules.engines.hardware import ThermalChannel
from backend.modules.engines.releases import EngineError
from backend.modules.engines.service import Engines
from backend.modules.games.models import Game
from backend.modules.games.store import GameStore

ORIGIN = "http://127.0.0.1:8765"


def request(game: Game, **updates: object) -> RequestSpec:
    return RequestSpec.model_validate(
        spec(game).model_dump(exclude={"id", "created_at_ms"}) | updates
    )


def setup_database(path: Path) -> tuple[sa.Engine, Queue, Game]:
    engine = create_database_engine(path)
    migrate_database(engine, path)
    add_profile(engine)
    games = GameStore(engine)
    game = sample_game(profile_id(engine))
    games.create(game)
    return engine, Queue(AnalysisStore(games)), game


def test_scheduling_lifecycle_and_retry(tmp_path: Path) -> None:
    engine, queue, game = setup_database(tmp_path / "queue.sqlite3")
    with pytest.raises(AnalysisError, match="equivalent"):
        queue.enqueue([request(game), request(game)])
    assert queue.list_jobs(0, 10) == []
    first, second, third = queue.enqueue(
        [
            request(game),
            request(game, engine_version="18"),
            request(game, engine_version="17", priority=4),
        ]
    )
    lease = uuid4()
    claimed = queue.claim(lease)
    assert claimed and claimed.sequence == third.sequence
    assert queue.claim(uuid4()) is None
    paused = queue.change(third.run.id, "pause", None)
    queue.recover()
    assert queue.get(third.run.id) == paused
    claimed = queue.claim(lease)
    assert claimed and claimed.sequence == first.sequence
    queue.stop_claim(first.run.id, lease, "executor failed", pause=False)
    assert queue.get(first.run.id).run.failure == "executor failed"
    retry = queue.change(first.run.id, "retry", None)
    assert retry.run.id != first.run.id
    queue.change(second.run.id, "priority", -1)
    claimed = queue.claim(lease)
    assert claimed and claimed.sequence == retry.sequence
    assert queue.change(retry.run.id, "cancel", None).run.status == "cancelled"
    repeated = queue.change(retry.run.id, "reanalyze", None)
    assert repeated.run.id not in (first.run.id, retry.run.id)
    engine.dispose()


def test_atomic_checkpoint_recovery_deletion_and_backup(tmp_path: Path) -> None:
    path = tmp_path / "queue.sqlite3"
    engine, queue, game = setup_database(path)
    job = queue.enqueue([request(game)])[0]
    run_id = job.run.id
    old_lease, new_lease = uuid4(), uuid4()
    queue.claim(old_lease)
    first = position(0, "e2e4")
    with pytest.raises(AnalysisError):
        queue.publish(
            run_id,
            old_lease,
            Step(
                checkpoint=99,
                evidence=EvidenceBatch(positions=[first, position(999, "e2e4")]),
            ),
        )
    assert queue.get(run_id).committed_steps == 0
    assert queue.get(run_id).run.coverage.positions_recorded == 0
    queue.publish(run_id, old_lease, Step(checkpoint=1, evidence=EvidenceBatch(positions=[first])))
    queue.claim(old_lease)
    service = BackupService(path)
    archive = service.create("manual")
    preview = service.prepare(service.listed(archive.id), lambda _: None)
    queue.recover()
    resumed = queue.claim(new_lease)
    assert resumed and resumed.checkpoint == resumed.committed_steps == 1
    queue.publish(run_id, old_lease, Step(checkpoint=99, completed=True))
    assert queue.get(run_id).checkpoint == 1
    queue.publish(run_id, new_lease, Step(checkpoint=2, completed=True))
    assert queue.get(run_id).run.coverage.positions_recorded == 1
    assert queue.get(run_id).status == "completed"
    service.restore(preview.token, engine)
    queue.recover()
    assert queue.get(run_id).checkpoint == 1
    assert queue.get(run_id).status == "queued"
    assert service.export(engine)["schema_revision"] == "0017_analysis_queue"
    assert queue.store.delete_game(game.id)
    assert queue.list_jobs(0, 10) == []
    service.close()
    engine.dispose()


@pytest.mark.anyio
async def test_local_api_and_additive_migration(tmp_path: Path) -> None:
    path = tmp_path / "queue.sqlite3"
    engine = create_database_engine(path)
    migrate_database(engine, path, revision="0016_analysis_verification")
    add_profile(engine)
    games = GameStore(engine)
    game = sample_game(profile_id(engine))
    games.create(game)
    independent = AnalysisStore(games).create_run(spec(game))
    engine.dispose()
    app = create_app(path)
    url = "/api/analysis/jobs"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        data = request(game).model_dump(mode="json")
        assert (await client.post(url, json=data)).status_code == 403
        headers = {"origin": ORIGIN}
        response = await client.post(url, json=data, headers=headers)
        assert response.status_code == 201, response.text
        job = response.json()
        assert job["run"]["id"] != str(independent.id)
        assert (await client.post(url + "/batch", json=[data], headers=headers)).status_code == 409
        detail = f"{url}/{job['run']['id']}"
        for action, state in [("pause", "paused"), ("resume", "queued"), ("cancel", "cancelled")]:
            response = await client.patch(detail, json={"action": action}, headers=headers)
            assert response.json()["status"] == state
        assert (await client.get(url)).json()[0]["committed_steps"] == 0
        assert len(app.state.analysis_store.history(game.id)) == 2


class DeterministicExecutor:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.configuration_matches = True

    async def configuration(self, spec: RunSpec, engines: Engines) -> EngineConfiguration:
        return (
            spec.configuration
            if self.configuration_matches
            else EngineConfiguration(
                threads=1,
                hash_mib=1,
            )
        )

    async def step(self, job: Job, engines: Engines) -> Step:
        self.started.set()
        await self.release.wait()
        return Step(checkpoint=job.committed_steps + 1, completed=True)


@pytest.mark.anyio
async def test_worker_exclusivity_cancellation_restore_and_thermal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "live.sqlite3"
    engine, queue, game = setup_database(path)
    engine.dispose()
    app = create_app(path)
    executor = DeterministicExecutor()
    sensor = tmp_path / "temp"
    sensor.write_text("40000")
    monkeypatch.setattr(
        "backend.modules.analysis.worker.thermal_channels",
        lambda: [
            ThermalChannel(name="CPU", path=sensor, critical_c=None, warning_c=None, source="test"),
        ],
    )
    async with app.router.lifespan_context(app):
        engines = app.state.engines
        monkeypatch.setattr(
            engines,
            "analysis_selection",
            lambda: (
                SimpleNamespace(sha256=spec(game).engine_sha256),
                Path("unused"),
            ),
        )
        queue = app.state.analysis_worker.queue
        worker = Worker(queue, engines, executor)
        job = queue.enqueue([request(game)])[0]
        engines.configuring = True
        await worker.tick()
        assert queue.get(job.run.id).status == "queued"
        assert not executor.started.is_set()
        engines.configuring = False
        task = asyncio.create_task(worker.tick())
        await asyncio.wait_for(executor.started.wait(), 2)
        with pytest.raises(EngineError, match="in progress"):
            engines.require_idle()
        async with asyncio.timeout(2), engines.gate.enter(exclusive=True) as admitted:
            assert admitted
        await task
        assert queue.get(job.run.id).status == "queued"
        executor.started.clear()
        task = asyncio.create_task(worker.tick())
        await asyncio.wait_for(executor.started.wait(), 2)
        queue.change(job.run.id, "cancel", None)
        await asyncio.wait_for(task, 2)
        assert queue.get(job.run.id).committed_steps == 0
        job = queue.change(job.run.id, "reanalyze", None)
        sensor.write_text("95000")
        await worker.tick()
        assert queue.get(job.run.id).reason == "thermal_critical"
        with pytest.raises(EngineError):
            await worker.resume(job.run.id)
        sensor.write_text("40000")
        with monkeypatch.context() as wrong_engine:
            wrong_engine.setattr(
                engines,
                "analysis_selection",
                lambda: (SimpleNamespace(sha256="b" * 64), Path("unused")),
            )
            with pytest.raises(AnalysisError, match="engine differs"):
                await worker.resume(job.run.id)
        executor.configuration_matches = False
        with pytest.raises(AnalysisError, match="settings differ"):
            await worker.resume(job.run.id)
        executor.configuration_matches = True
        await worker.resume(job.run.id)
        executor.release.set()
        await worker.tick()
        assert queue.get(job.run.id).status == "completed"
        assert queue.get(job.run.id).run.coverage.positions_recorded == 0
