import asyncio
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_analysis_queue import DeterministicExecutor, request, setup_database

from backend.app import create_app
from backend.modules.analysis.performance import (
    Performance,
    PhaseProgress,
    PhaseTiming,
    Profile,
    Progress,
    Timing,
    remaining,
)
from backend.modules.analysis.queue import Queue, Step
from backend.modules.analysis.worker import Worker
from backend.modules.backup.service import BackupService
from backend.modules.engines.hardware import ThermalChannel
from backend.modules.engines.thermal import ThermalMonitor, ThermalStatus


def test_history_recovery_configuration_priority_and_pause(tmp_path: Path) -> None:
    db, queue, game = setup_database(tmp_path / "eta.sqlite3")
    source = queue.store.source_fingerprint(game.id)
    spec = request(game)

    for search_ms in (100, 150):
        job = queue.enqueue_standard(spec, source)
        assert job.eta.active is None
        for index in range(len(game.moves) + 1):
            lease = uuid4()
            work = queue.claim(lease)
            assert work and work.run.id == job.run.id
            assert queue.publish(
                job.run.id,
                lease,
                Step(checkpoint=index, completed=index == len(game.moves)),
                Timing(search_ms=search_ms, reuse_ms=1, cooling_ms=20),
            )
    queue = Queue(queue.store)
    first = queue.enqueue_standard(spec, source)
    later = queue.enqueue_standard(
        request(game, configuration=spec.configuration.model_copy(update={"hash_mib": 64})),
        source,
    )
    assert queue.get(later.run.id).eta.active is None
    assert queue.status().eta.active is None
    initial = queue.get(first.run.id)
    assert initial.eta.active and initial.eta.elapsed
    assert initial.eta.elapsed.high_ms > initial.eta.active.high_ms
    assert initial.progress.standard.completed == 0
    queue.change(later.run.id, "priority", 10)
    assert queue.get(first.run.id).eta.elapsed is None
    page = queue.list_jobs(first.sequence - 1, 1)
    assert len(page) == 1 and page[0].eta == queue.get(first.run.id).eta
    assert page[0].eta.active == initial.eta.active
    queue.change(later.run.id, "pause", None)
    assert queue.get(first.run.id).eta.elapsed == initial.eta.elapsed
    lease = uuid4()
    work = queue.claim(lease)
    assert work and work.run.id == first.run.id
    queue.recover()
    work.timing.search_ms = 25
    queue.settle_interruption(work, lease)
    recovered = Queue(queue.store).get(first.run.id)
    assert recovered.status == "queued"
    assert recovered.performance.standard.steps == 0
    assert recovered.performance.standard.interrupted.search_ms == 25
    assert recovered.progress == initial.progress
    queue.set_paused(True)
    assert queue.status().eta.active
    assert queue.status().eta.elapsed is None
    assert queue.get(first.run.id).eta.elapsed is None
    assert queue.get(first.run.id).eta.active == initial.eta.active
    queue.validate_snapshot()
    db.dispose()


def test_critical_estimate_uses_known_candidates_and_reuse() -> None:
    history = [
        Profile(
            standard_total=40,
            candidates=4,
            timing=Performance(
                critical=PhaseTiming(
                    steps=9,
                    hits=9 if reused else 0,
                    lookups=9,
                    search_ms=0 if reused else 10000,
                    reuse_ms=10,
                    database_ms=100,
                )
            ),
        )
        for reused in (False, False, True, True)
    ]
    progress = Progress(
        phase="critical",
        standard=PhaseProgress(completed=40, total=40),
        critical=PhaseProgress(completed=2, total=4),
    )
    mixed = remaining(progress, Performance(), history, scheduled=True)
    warm = remaining(
        progress,
        Performance(critical=PhaseTiming(steps=5, lookups=5, hits=5)),
        history,
        scheduled=True,
    )
    assert warm.active and mixed.active and warm.elapsed
    assert warm.active.high_ms < mixed.active.high_ms
    assert warm.elapsed.high_ms > warm.active.high_ms
    later = progress.model_copy(update={"critical": PhaseProgress(completed=3, total=4)})
    reduced = remaining(later, Performance(), history, scheduled=True)
    assert reduced.active and reduced.active.high_ms < mixed.active.high_ms
    assert remaining(progress, Performance(), history[:1], scheduled=True).active is None


@pytest.mark.anyio
async def test_worker_cooling_is_bounded_and_cancelled_before_search(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "cooling.sqlite3"
    db, _, game = setup_database(path)
    db.dispose()
    app = create_app(path, analysis_executor=None)
    sensor = tmp_path / "temp"
    sensor.write_text("82000")
    monkeypatch.setattr(
        "backend.modules.analysis.worker.thermal_channels",
        lambda: [
            ThermalChannel(name="test", path=sensor, critical_c=None, warning_c=None, source="test")
        ],
    )
    monkeypatch.setattr("backend.modules.engines.thermal.MIN_COOLDOWN_SECONDS", 0.01)
    monkeypatch.setattr("backend.modules.engines.thermal.MAX_COOLDOWN_SECONDS", 0.02)
    monkeypatch.setattr("backend.modules.engines.thermal.SAMPLE_SECONDS", 0.005)
    entered = asyncio.Event()
    real_cooldown = ThermalMonitor.queue_cooldown

    async def observe(monitor: ThermalMonitor) -> bool:
        entered.set()
        return await real_cooldown(monitor)

    monkeypatch.setattr(ThermalMonitor, "queue_cooldown", observe)
    async with app.router.lifespan_context(app):
        service = app.state.analysis_worker
        queue = service.queue
        engines = service.engines
        spec = request(game)
        monkeypatch.setattr(
            engines,
            "analysis_selection",
            lambda: (SimpleNamespace(sha256=spec.engine_sha256), Path("unused")),
        )
        executor = DeterministicExecutor()
        executor.release.set()
        worker = Worker(queue, engines, executor)
        first = queue.enqueue([spec])[0]

        # Hold a single cooling attempt open to make cancellation ordering deterministic.
        async def hold(_: ThermalMonitor) -> bool:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError("Cooling should be cancelled.")

        with monkeypatch.context() as patch:
            patch.setattr(ThermalMonitor, "queue_cooldown", hold)
            task = asyncio.create_task(worker.tick())
            await asyncio.wait_for(entered.wait(), 2)
            queue.change(first.run.id, "cancel", None)
            await asyncio.wait_for(task, 2)
        cancelled = queue.get(first.run.id)
        assert not executor.started.is_set()
        assert cancelled.committed_steps == 0
        assert cancelled.performance.standard.interrupted.cooling_ms > 0
        second = queue.change(first.run.id, "reanalyze", None)
        await asyncio.wait_for(worker.tick(), 2)
        completed = queue.get(second.run.id)
        assert completed.status == "completed"
        assert completed.performance.standard.cooling_intervals == 1
        assert completed.performance.standard.cooling_ms > 0
    assert ThermalMonitor.needs_cooling(
        ThermalStatus(level="normal", temperature_c=79, warning_c=80), warm=True
    )
    assert not ThermalMonitor.needs_cooling(
        ThermalStatus(level="normal", temperature_c=77, warning_c=80), warm=True
    )


def test_existing_job_gains_progress_metadata_without_fabricated_measurements(
    tmp_path: Path,
) -> None:
    from backend.database.migration import migrate_database

    path = tmp_path / "legacy.sqlite3"
    db, previous, game = setup_database(path, revision="0020_evidence_reuse")
    job = previous.enqueue([request(game)])[0]
    lease = uuid4()
    assert previous.claim(lease)
    assert previous.publish(job.run.id, lease, Step(checkpoint=1))
    backup = BackupService(path)
    archive = backup.create("manual")
    migrate_database(db, path, protect=False)
    staged = backup.prepare(backup.listed(archive.id), lambda _: None)
    backup.restore(staged.token, db)
    backup.close()

    queue = Queue(previous.store)
    restored = queue.get(job.run.id)
    assert restored.progress.standard.completed == 1
    assert restored.progress.standard.total == len(game.moves) + 1
    assert restored.performance == Performance()
    assert restored.eta.active is None
    assert queue.claim(lease)
    assert queue.publish(job.run.id, lease, Step(checkpoint=2), Timing(search_ms=10))
    measured = queue.get(job.run.id)
    assert measured.performance.standard.steps == 1
    assert measured.performance.standard.search_ms == 10
    assert measured.progress.standard.completed == 2
    queue.validate_snapshot()
    db.dispose()
