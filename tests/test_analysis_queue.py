import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from chess import STARTING_FEN
from httpx import ASGITransport, AsyncClient
from test_analysis_data import add_profile, position, spec
from test_games import profile_id, sample_game

from backend.app import create_app
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.analysis.models import EngineConfiguration, EvidenceBatch, RunSpec
from backend.modules.analysis.performance import Timing
from backend.modules.analysis.queue import Queue, RequestSpec, Step, Work
from backend.modules.analysis.store import AnalysisError, AnalysisStore
from backend.modules.analysis.worker import Worker
from backend.modules.backup.service import BackupService
from backend.modules.engines.analysis import Limits, Position, Result
from backend.modules.engines.hardware import ThermalChannel
from backend.modules.engines.releases import EngineError
from backend.modules.engines.service import Engines
from backend.modules.engines.store import Installation
from backend.modules.games.models import Game
from backend.modules.games.store import GameStore

ORIGIN = "http://127.0.0.1:8765"


def request(game: Game, **updates: object) -> RequestSpec:
    return RequestSpec.model_validate(
        spec(game).model_dump(exclude={"id", "created_at_ms"}) | updates
    )


def setup_database(path: Path, *, revision: str = "head") -> tuple[sa.Engine, Queue, Game]:
    engine = create_database_engine(path)
    migrate_database(engine, path, revision=revision)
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
            Timing(search_ms=10),
        )
    assert queue.get(run_id).committed_steps == 0
    assert queue.get(run_id).performance.standard.search_ms == 0
    assert queue.get(run_id).run.coverage.positions_recorded == 0
    queue.publish(
        run_id,
        old_lease,
        Step(checkpoint=1, evidence=EvidenceBatch(positions=[first])),
        Timing(search_ms=10),
    )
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
    assert queue.get(run_id).performance.standard.search_ms == 10
    assert service.export(engine)["schema_revision"] == "0021_analysis_performance"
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
    app = create_app(path, analysis_executor=None)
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
        overview = await client.get("/api/analysis/overview")
        assert overview.headers["cache-control"] == "no-store"
        assert overview.json()["without_analysis"] == 1
        assert overview.json()["recent"][0]["id"] == str(game.id)
        assert overview.json()["recent"][0]["has_job"] is True
        game_url = f"/api/games/{game.id}"
        assert (await client.get(game_url)).json()["moves"][0]["uci"] == "e2e4"
        history = await client.get(f"{game_url}/analysis")
        assert history.headers["cache-control"] == "no-store"
        assert [run["id"] for run in history.json()] == [job["run"]["id"], str(independent.id)]
        proof = await client.get(f"/api/analysis/runs/{independent.id}")
        assert proof.json()["run"]["game_id"] == str(game.id)
        assert proof.json()["positions"] == []
        assert (await client.get(f"/api/analysis/runs/{uuid4()}")).status_code == 404
        assert (await client.get(f"/api/games/{uuid4()}")).status_code == 404
        assert (await client.get("/api/analysis/runs/invalid")).status_code == 422
        assert (await client.get(url, params={"after": 2**63})).status_code == 422
        assert (await client.post(url + "/batch", json=[data], headers=headers)).status_code == 409
        detail = f"{url}/{job['run']['id']}"
        status_url = f"{url}/status"
        assert (await client.get(detail)).json() == job
        assert (await client.get(f"{url}/{independent.id}")).status_code == 404
        assert (await client.patch(status_url, json={"paused": True})).status_code == 403
        response = await client.patch(status_url, json={"paused": True}, headers=headers)
        assert response.json() == {
            "eta": {"active": None, "elapsed": None},
            "paused": True,
            "counts": dict(queued=1, running=0, paused=0, completed=0, failed=0, cancelled=0),
        }
        for action, state in [("pause", "paused"), ("resume", "queued"), ("cancel", "cancelled")]:
            response = await client.patch(detail, json={"action": action}, headers=headers)
            assert response.json()["status"] == state
        assert (await client.get(url)).json()[0]["committed_steps"] == 0
        assert (await client.get(url, params={"active_only": "true"})).json() == []
        assert (await client.get(status_url)).json()["counts"]["cancelled"] == 1
        response = await client.patch(status_url, json={"paused": False}, headers=headers)
        assert response.json()["paused"] is False
        assert len(app.state.analysis_store.history(game.id)) == 2


class DeterministicExecutor:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.configuration_matches = True

    async def configuration(
        self, spec: RunSpec, engines: Engines, owner: object, selection: tuple[Installation, Path]
    ) -> EngineConfiguration:
        return (
            spec.configuration
            if self.configuration_matches
            else EngineConfiguration(
                threads=1,
                hash_mib=1,
            )
        )

    async def step(self, job: Work, engines: Engines, owner: object) -> Step:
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
    app = create_app(path, analysis_executor=None)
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
        has_queued_work = worker.queue.has_queued_work

        def check_idle_poll() -> bool:
            assert not engines.operation_busy
            return has_queued_work()

        with monkeypatch.context() as patch:
            patch.setattr(queue, "has_queued_work", check_idle_poll)
            patch.setattr(queue, "claim", lambda _: pytest.fail("Empty queue attempted a claim"))
            await worker.tick()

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


def test_global_pause_preserves_checkpoint_and_individual_pause(tmp_path: Path) -> None:
    path = tmp_path / "queue.sqlite3"
    engine, queue, game = setup_database(path)
    active, individual = queue.enqueue([request(game), request(game, engine_version="18")])
    queue.change(individual.run.id, "pause", None)
    lease = uuid4()
    assert queue.claim(lease)
    queue.publish(active.run.id, lease, Step(checkpoint=1))
    lease = uuid4()
    assert queue.claim(lease)
    assert queue.set_paused(True).counts["queued"] == 1
    queue.publish(active.run.id, lease, Step(checkpoint=2, completed=True))
    engine.dispose()

    engine = create_database_engine(path)
    queue = Queue(AnalysisStore(GameStore(engine)))
    queue.recover()
    assert queue.status().paused
    assert queue.claim(uuid4()) is None
    assert queue.get(individual.run.id).status == "paused"
    queue.set_paused(False)
    claimed = queue.claim(uuid4())
    assert claimed and claimed.run.id == active.run.id and claimed.checkpoint == 1
    assert queue.get(individual.run.id).status == "paused"
    engine.dispose()


@pytest.mark.anyio
async def test_resume_rejects_restore_and_same_timestamp_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "resume.sqlite3"
    engine, queue, game = setup_database(path)
    engine.dispose()
    app = create_app(path, analysis_executor=None)
    async with app.router.lifespan_context(app):
        engines = app.state.engines
        queue = app.state.analysis_worker.queue
        worker = Worker(queue, engines, DeterministicExecutor())
        monkeypatch.setattr("backend.modules.analysis.queue.now_ms", lambda: 10)
        job = queue.enqueue([request(game)])[0]
        run_id = job.run.id
        queue.change(run_id, "pause", None)
        validating = asyncio.Event()
        validated = asyncio.Event()

        async def compatible(job: Work, owner: object) -> None:
            validating.set()
            await validated.wait()

        monkeypatch.setattr(worker, "_compatible", compatible)
        resume = asyncio.create_task(worker.resume(run_id))
        await asyncio.wait_for(validating.wait(), 2)
        queue.change(run_id, "priority", 1)
        queue.change(run_id, "priority", 0)
        validated.set()
        with pytest.raises(AnalysisError, match="current job state"):
            await resume

        validating.clear()
        validated.clear()
        resume = asyncio.create_task(worker.resume(run_id))
        await asyncio.wait_for(validating.wait(), 2)

        async def restore() -> None:
            async with engines.gate.enter(exclusive=True) as admitted:
                assert admitted

        restoration = asyncio.create_task(restore())
        await asyncio.sleep(0)
        assert engines.gate.restoring
        assert not restoration.done()
        with pytest.raises(AnalysisError, match="restoration"):
            await worker.resume(run_id)
        validated.set()
        with pytest.raises(AnalysisError, match="restoration"):
            await resume
        await asyncio.wait_for(restoration, 2)
        assert queue.get(run_id).status == "paused"


@pytest.mark.anyio
async def test_queue_executor_can_search_and_competing_operations_are_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "owner.sqlite3"
    engine, queue, game = setup_database(path)
    engine.dispose()
    app = create_app(path, analysis_executor=None)
    position = Position(fen=STARTING_FEN, limits=Limits(depth=1))
    result = Result.model_construct()
    searching = asyncio.Event()
    release = asyncio.Event()

    async def search(*args: object) -> Result:
        searching.set()
        await release.wait()
        return result

    class SearchExecutor(DeterministicExecutor):
        async def step(self, job: Work, engines: Engines, owner: object) -> Step:
            assert (
                await engines.analysis.run(
                    position, engines.analysis_selection, engines.analysis_resources, owner=owner
                )
                is result
            )
            return Step(checkpoint=1, completed=True)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        engines = app.state.engines
        monkeypatch.setattr(engines.analysis, "_search", AsyncMock(side_effect=search))
        monkeypatch.setattr(
            engines,
            "analysis_selection",
            lambda: (SimpleNamespace(sha256=spec(game).engine_sha256), Path("unused")),
        )
        monkeypatch.setattr("backend.modules.analysis.worker.thermal_channels", lambda: [])
        queue = app.state.analysis_worker.queue
        job = queue.enqueue([request(game)])[0]
        worker = Worker(queue, engines, SearchExecutor())
        tick = asyncio.create_task(worker.tick())
        try:
            await asyncio.wait_for(searching.wait(), 2)
            url = "/api/engines/analysis"
            headers = {"origin": ORIGIN}
            assert (
                await client.post(url, json=position.model_dump(mode="json"), headers=headers)
            ).status_code == 409
            assert (await client.delete(url, headers=headers)).status_code == 409
            with pytest.raises(EngineError, match="in progress"), engines.reserve_analysis():
                pytest.fail("A competing reservation was admitted.")
            with pytest.raises(EngineError, match="in progress"):
                await engines.analysis.cancel(owner=object())
        finally:
            release.set()
            await asyncio.wait_for(tick, 2)
        assert queue.get(job.run.id).status == "completed"
        assert (
            await engines.analysis.run(
                position, engines.analysis_selection, engines.analysis_resources
            )
            is result
        )


@pytest.mark.anyio
@pytest.mark.parametrize("interruption", ["restore", "source"])
async def test_standard_admission_rejects_stale_preparation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    interruption: str,
) -> None:
    from test_standard_analysis import request as standard_request

    path = tmp_path / "standard-admission.sqlite3"
    engine, _, game = setup_database(path)
    engine.dispose()
    app = create_app(path, analysis_executor=None)
    preparing = asyncio.Event()
    release = asyncio.Event()

    async def prepare(*args: object) -> RequestSpec:
        preparing.set()
        await release.wait()
        return standard_request(game)

    monkeypatch.setattr("backend.api.analysis_queue.prepare_request", prepare)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        queue = app.state.analysis_worker.queue
        gate = app.state.engines.gate

        async def restore() -> None:
            async with gate.enter(exclusive=True) as granted:
                assert granted

        url = "/api/analysis/jobs/standard"
        headers = {"origin": ORIGIN}
        pending = asyncio.create_task(
            client.post(url, json={"game_id": str(game.id)}, headers=headers)
        )
        await asyncio.wait_for(preparing.wait(), 2)
        assert gate.active >= 2
        if interruption == "restore":
            restoring = asyncio.create_task(restore())
            await asyncio.sleep(0)
            assert gate.restoring and not restoring.done()
            assert (
                await client.post(url, json={"game_id": str(game.id)}, headers=headers)
            ).status_code == 503
        else:
            assert queue.store.delete_game(game.id)
            queue.store.games.create(game.model_copy(update={"moves": ()}))
        release.set()
        response = await asyncio.wait_for(pending, 2)
        assert response.status_code == 409
        assert queue.list_jobs(0, 10) == []
        if interruption == "restore":
            await asyncio.wait_for(restoring, 2)
