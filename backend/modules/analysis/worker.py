"""Single asynchronous consumer for bounded analysis steps."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from pathlib import Path
from time import monotonic_ns
from typing import Any, Protocol
from uuid import UUID, uuid4

from backend.modules.analysis.models import EngineConfiguration, RunSpec
from backend.modules.analysis.performance import POLL_SECONDS
from backend.modules.analysis.queue import Job, Queue, Step, Work
from backend.modules.analysis.store import AnalysisError
from backend.modules.engines.hardware import thermal_channels
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError
from backend.modules.engines.service import Engines
from backend.modules.engines.store import Installation
from backend.modules.engines.thermal import ThermalMonitor

logger = logging.getLogger(__name__)
StepOperation = Callable[[], Coroutine[Any, Any, Step]]


class Executor(Protocol):
    async def configuration(
        self, spec: RunSpec, engines: Engines, owner: object, selection: tuple[Installation, Path]
    ) -> EngineConfiguration:
        """Return effective settings without running a search."""
        ...

    async def step(self, job: Work, engines: Engines, owner: object) -> Step:
        """Execute one bounded unit from the last committed checkpoint.

        Cancellation must drain any owned engine work before returning.
        """
        ...


class Worker:
    def __init__(self, queue: Queue, engines: Engines, executor: Executor | None) -> None:
        self.queue = queue
        self.engines = engines
        self.executor = executor
        self._warm = False

    async def _compatible(self, job: Work, owner: object) -> None:
        if self.executor is None:
            raise AnalysisError("No analysis executor is installed.")
        selection = await disk(self.engines.analysis_selection)
        if selection[0].sha256 != job.run.engine_sha256:
            raise AnalysisError("The selected engine differs from the requested engine.")
        effective = await self.executor.configuration(job.run, self.engines, owner, selection)
        if effective != job.run.configuration:
            raise AnalysisError("Effective engine settings differ from the requested settings.")

    async def _thermal(self) -> ThermalMonitor:
        return ThermalMonitor(await disk(thermal_channels), lambda _: None)

    async def resume(self, run_id: UUID) -> Job:
        async with self.engines.gate.enter() as granted:
            if not granted:
                raise AnalysisError("A backup restoration is in progress.")
            candidate = await disk(lambda: self.queue.resume_candidate(run_id))
            job, _ = candidate
            if job.status != "paused":
                raise AnalysisError("Only paused jobs can be resumed.")
            with self.engines.reserve_analysis() as owner:
                if self.executor is not None or job.committed_steps or job.reason != "user":
                    await self._compatible(job, owner)
                if job.reason == "thermal_critical":
                    monitor = await self._thermal()
                    if (await monitor.sample()).level != "normal":
                        raise AnalysisError(
                            "A normal temperature reading is required before resuming."
                        )
                return await self.queue.store.admitted(
                    lambda: self.queue.change(run_id, "resume", None, approved=candidate)
                )

    async def _cool(self, monitor: ThermalMonitor, job: Work) -> None:
        sample = await monitor.sample()
        self._warm = monitor.needs_cooling(sample, self._warm)
        if self._warm:
            start = monotonic_ns()
            job.timing.cooling_intervals += 1
            try:
                self._warm = await monitor.queue_cooldown()
            finally:
                job.timing.cooling_ms += (monotonic_ns() - start) / 1e6

    async def _execute(self, job: Work, lease: UUID, owner: object, started: int) -> None:
        executor = self.executor
        assert executor is not None
        identity = job.run.id
        published = False

        async def step() -> Step:
            await self._cool(monitor, job)
            await self._compatible(job, owner)
            return await executor.step(job, self.engines, owner)

        try:
            monitor = await self._thermal()
            async with asyncio.TaskGroup() as tasks:
                work = tasks.create_task(self._guard(monitor, step))
                while not work.done():
                    await asyncio.wait({work}, timeout=POLL_SECONDS)
                    if self.engines.gate.restoring or not await disk(
                        lambda: self.queue.owns(identity, lease)
                    ):
                        work.cancel()
                        break
            self._warm |= monitor.warning_observed
            if work.cancelled():
                if self.engines.gate.restoring:
                    await disk(self.queue.recover)
                return
            result, step_error = work.result()
            if step_error is not None:
                raise step_error
            assert result is not None
            self._finish_timing(job, started)
            published = await disk(lambda: self.queue.publish(identity, lease, result, job.timing))
        except EngineError as error:
            thermal = error.code == "thermal_critical"
            reason = error.code if thermal else str(error)
            await disk(
                lambda: self.queue.stop_claim(
                    identity,
                    lease,
                    reason,
                    pause=thermal,
                )
            )
        except AnalysisError as error:
            reason = str(error)
            await disk(lambda: self.queue.stop_claim(identity, lease, reason, pause=False))
        except Exception:
            logger.exception("Analysis job step failed")
            await disk(
                lambda: self.queue.stop_claim(
                    identity,
                    lease,
                    "Analysis step failed. See the application log.",
                    pause=False,
                )
            )
        finally:
            if not published:
                self._finish_timing(job, started)
                await disk(lambda: self.queue.settle_interruption(job, lease))

    @staticmethod
    def _finish_timing(job: Work, started: int) -> None:
        timing = job.timing
        elapsed = (monotonic_ns() - started) / 1e6 - timing.cooling_ms
        timing.processing_ms = max(
            0, elapsed - timing.search_ms - timing.database_ms - timing.reuse_ms
        )

    @staticmethod
    async def _guard(
        monitor: ThermalMonitor, step: StepOperation
    ) -> tuple[Step | None, Exception | None]:
        try:
            return await monitor.guard(step), None
        except Exception as error:
            return None, error

    async def tick(self) -> None:
        if self.executor is None or self.engines.operation_busy or self.engines.analysis.busy:
            return
        async with self.engines.gate.enter() as granted:
            if not granted or not await disk(self.queue.has_queued_work):
                return
            # Another operation may have started while checking for queued work.
            if (
                self.engines.gate.restoring
                or self.engines.operation_busy
                or self.engines.analysis.busy
            ):
                return
            with self.engines.reserve_analysis() as owner:
                lease = uuid4()
                started = monotonic_ns()
                job = await disk(lambda: self.queue.claim(lease))
                if job is not None:
                    job.timing.database_ms += (monotonic_ns() - started) / 1e6
                    await self._execute(job, lease, owner, started)

    async def serve(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                logger.exception("Analysis queue worker could not process a job")
            await asyncio.sleep(POLL_SECONDS)
