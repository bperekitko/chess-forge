import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from anyio import to_thread
from sqlalchemy import Connection
from sqlalchemy.exc import SQLAlchemyError

from backend.core.restore_gate import RestoreGate
from backend.modules.games.online_models import Model
from backend.modules.games.online_repository import Interrupted, OnlineRepository

logger = logging.getLogger(__name__)


class ProviderError(ValueError):
    def __init__(
        self, message: str, *, kind: str = "response", retry_after: int | None = None
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.retry_after = retry_after


class JobState(Model):
    status: Literal[
        "idle", "running", "completed", "retry", "failed", "interrupted", "reconfirmation_required"
    ] = "idle"
    started_at: int | None = None
    finished_at: int | None = None
    succeeded_at: int | None = None
    retry_at: int | None = None
    failure_count: int = 0
    error: str | None = None

    def should_resume(self, *, startup: bool, now: int) -> bool:
        if self.status == "reconfirmation_required":
            return False
        return (
            (startup and self.retry_at is None)
            or self.status in {"running", "interrupted"}
            or (self.retry_at is not None and self.retry_at <= now)
        )

    def fail(self, error: ProviderError, now: int) -> None:
        self.status = "failed"
        self.finished_at = now
        self.error = str(error)
        self.failure_count += 1
        if error.kind in {"network", "rate_limit"}:
            self.status = "retry"
            backoff = min(900, 30 * 2 ** min(self.failure_count - 1, 5))
            self.retry_at = max(now + backoff, error.retry_after or now)


class SyncRuntime[Repo: OnlineRepository]:
    def __init__(self, repository: Repo, gate: RestoreGate) -> None:
        self.repo = repository
        self.gate = gate
        self.epoch = 0
        self.task: asyncio.Task[None] | None = None

    def invalidate(self) -> None:
        # The exclusive restore gate drains writes before invalidating in-flight replies.
        self.epoch += 1

    def _transaction[T](self, operation: Callable[[Connection], T], write: bool) -> T:
        transaction = self.repo.games.import_transaction if write else self.repo.engine.begin
        with transaction() as connection:
            return operation(connection)

    async def db[T](
        self,
        operation: Callable[[Connection], T],
        *,
        write: bool = False,
        epoch: int | None = None,
    ) -> T:
        async with self.gate.enter() as granted:
            if not granted or (epoch is not None and epoch != self.epoch):
                raise Interrupted
            work = asyncio.create_task(to_thread.run_sync(self._transaction, operation, write))
            try:
                return await asyncio.shield(work)
            except asyncio.CancelledError:
                # A cancelled coroutine must keep its gate reservation until SQLite finishes.
                while not work.done():
                    try:
                        await asyncio.shield(work)
                    except asyncio.CancelledError:
                        continue
                    except Exception:
                        break
                if not work.cancelled() and work.exception() is not None:
                    logger.error(
                        "Cancelled %s database operation failed.",
                        self.repo.label,
                        exc_info=work.exception(),
                    )
                raise

    def _active(self) -> bool:
        return self.task is not None and not self.task.done()

    async def _supervise(
        self,
        stop: asyncio.Event,
        schedule: Callable[[bool], Awaitable[None]],
        close: Callable[[], Awaitable[None]],
    ) -> None:
        startup = True
        try:
            while not stop.is_set():
                try:
                    if not self._active():
                        await schedule(startup)
                    startup = False
                except Interrupted:
                    pass
                except (SQLAlchemyError, ValueError):
                    logger.exception(
                        "Could not check the %s synchronization state.", self.repo.label
                    )
                try:
                    await asyncio.wait_for(stop.wait(), timeout=10)
                except TimeoutError:
                    pass
        finally:
            if self.task is not None:
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            await close()
