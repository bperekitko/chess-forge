import asyncio
import logging
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from functools import partial
from time import time
from uuid import UUID

import sqlalchemy as sa
from anyio import to_thread
from sqlalchemy.exc import SQLAlchemyError

from backend.core.restore_gate import RestoreGate
from backend.modules.games.chess_com.client import Cache, ChessComClient, ProviderError
from backend.modules.games.chess_com.models import (
    Account,
    Confirmation,
    Filters,
    IndexState,
    Progress,
    RestoreOutcome,
    Review,
    ReviewDecision,
    State,
    Status,
    Suppression,
)
from backend.modules.games.chess_com.reconcile import (
    apply_batch,
    ingest,
    pending_count,
    prepare,
    resolve,
    review_rows,
)
from backend.modules.games.chess_com.repository import Archive, Conflict, Interrupted, Repository

logger = logging.getLogger(__name__)
BATCH_SIZE = 25
MAX_MONTHS_PER_JOB = 36
RECONFIRM_ACCOUNT = "The Chess.com account identity changed. Confirm the account again."


def _month(value: date) -> str:
    return value.strftime("%Y/%m")


def _archive_window(
    account: Account,
    months: list[str],
    checked: dict[str, Archive],
    today: date,
) -> list[str]:
    filters, state = account.filters, account.state
    filtered = [
        month
        for month in reversed(months)
        if (filters.since is None or month >= _month(filters.since))
        and (filters.until is None or month <= _month(filters.until))
    ]
    if not state.initial_complete:
        return [month for month in filtered if month not in checked]

    previous = today.replace(day=1) - timedelta(days=1)
    recent = {_month(today), _month(previous)}
    recent.update(filtered[:2])  # Dormant accounts can publish late changes to their last archive.
    selected = [month for month in filtered if month in recent or month not in state.known_months]
    older = [month for month in filtered if month in checked and month not in selected]
    if older:
        selected.append(min(older, key=lambda month: checked[month].checked_at))
    return selected


class ChessCom:
    def __init__(self, repository: Repository, client: ChessComClient, gate: RestoreGate) -> None:
        self.repo = repository
        self.client = client
        self.gate = gate
        self.epoch = 0
        self.task: asyncio.Task[None] | None = None

    def invalidate(self) -> None:
        # Called while the restore gate is exclusive. A response in flight becomes unusable.
        self.epoch += 1

    def _transaction[T](self, operation: Callable[[sa.Connection], T], write: bool) -> T:
        with self.repo.engine.begin() as connection:
            if write:
                self.repo.games.lock_for_import(connection)
            return operation(connection)

    async def db[T](
        self,
        operation: Callable[[sa.Connection], T],
        *,
        write: bool = False,
        epoch: int | None = None,
    ) -> T:
        async with self.gate.enter() as granted:
            if not granted or (epoch is not None and epoch != self.epoch):
                raise Interrupted
            return await to_thread.run_sync(self._transaction, operation, write)

    async def status(self) -> Status:
        def read(connection: sa.Connection) -> Status:
            config = self.repo.profiles.read(connection)
            return Status(
                suggested_username=config.profile.chess_com_username if config else None,
                account=self.repo.account(connection),
                pending_reviews=pending_count(self.repo, connection),
                suppressed_games=connection.scalar(
                    sa.select(sa.func.count()).select_from(self.repo.suppression)
                )
                or 0,
            )

        return await self.db(read)

    async def configure(self, selection: Confirmation) -> Account:
        epoch = self.epoch
        await self.db(self.repo.profile_id, epoch=epoch)
        player = await self.client.player(selection.username)
        return await self.db(
            lambda connection: self.repo.configure(connection, player, selection.filters),
            write=True,
            epoch=epoch,
        )

    async def filters(self, filters: Filters) -> Account:
        def write(connection: sa.Connection) -> Account:
            account = self.repo.account(connection)
            if account is None:
                raise Conflict("Confirm a Chess.com account first.")
            return self.repo.change_filters(connection, account, filters)

        return await self.db(write, write=True)

    def _active(self) -> bool:
        return self.task is not None and not self.task.done()

    async def start(self) -> None:
        epoch = self.epoch
        account = await self.db(self.repo.account, epoch=epoch)
        if account is None:
            raise Conflict("Confirm a Chess.com account first.")
        if self._active():
            raise Conflict("Chess.com synchronization is already running.")
        if account.state.status == "reconfirmation_required":
            raise Conflict(RECONFIRM_ACCOUNT)
        if account.state.retry_at is not None and account.state.retry_at > int(time()):
            raise Conflict("Chess.com synchronization is waiting for its retry time.")
        self.task = asyncio.create_task(self._run(account, epoch))

    async def serve(self, stop: asyncio.Event) -> None:
        startup = True
        try:
            while not stop.is_set():
                try:
                    if not self._active():
                        epoch = self.epoch
                        account = await self.db(self.repo.account, epoch=epoch)
                        if (
                            account is not None
                            and not self._active()
                            and account.state.status != "reconfirmation_required"
                            and (
                                (
                                    startup
                                    and account.filters.startup
                                    and account.state.retry_at is None
                                )
                                or account.state.status in {"running", "interrupted"}
                                or (
                                    account.state.retry_at is not None
                                    and account.state.retry_at <= int(time())
                                )
                            )
                        ):
                            self.task = asyncio.create_task(self._run(account, epoch))
                    startup = False
                except Interrupted:
                    pass
                except (SQLAlchemyError, ValueError):
                    logger.exception("Could not check the Chess.com synchronization state.")
                try:
                    await asyncio.wait_for(stop.wait(), timeout=10)
                except TimeoutError:
                    pass
        finally:
            if self.task is not None:
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            await self.client.close()

    async def _change(
        self,
        generation: UUID,
        epoch: int,
        update: Callable[[State], None],
    ) -> Account:
        def write(connection: sa.Connection) -> Account:
            account = self.repo.current(connection, generation)
            update(account.state)
            self.repo.save_state(connection, generation, account.state)
            return account

        return await self.db(write, write=True, epoch=epoch)

    async def _verify_account(self, account: Account, epoch: int) -> Account:
        player = await self.client.player(account.username)
        if player.id == account.player_id:
            return await self.db(
                lambda connection: self.repo.current(connection, account.generation), epoch=epoch
            )

        def require_confirmation(state: State) -> None:
            state.status = "reconfirmation_required"
            state.error = RECONFIRM_ACCOUNT
            state.finished_at = int(time())
            state.current_month = None
            state.retry_at = None

        return await self._change(account.generation, epoch, require_confirmation)

    async def _run(self, account: Account, epoch: int) -> None:
        generation = account.generation

        def begin(state: State) -> None:
            if state.status not in {"running", "interrupted", "retry"}:
                state.progress = Progress()
                state.started_at = int(time())
            state.started_at = state.started_at or int(time())
            state.status = "running"
            state.retry_at = None
            state.error = None
            state.finished_at = None

        try:
            account = await self._change(generation, epoch, begin)
            account = await self._verify_account(account, epoch)
            if account.state.status != "reconfirmation_required":
                await self._sync(account, epoch)
        except asyncio.CancelledError:

            def interrupted(state: State) -> None:
                state.status = "interrupted"
                state.finished_at = int(time())
                state.current_month = None

            try:
                await self._change(generation, epoch, interrupted)
            except Interrupted:
                pass
            except SQLAlchemyError:
                logger.exception("Could not checkpoint the interrupted Chess.com synchronization.")
            raise
        except Interrupted:
            return
        except ProviderError as error:
            await self._failure(generation, epoch, error)
        except (SQLAlchemyError, ValueError):
            logger.exception("Chess.com synchronization failed.")
            await self._failure(
                generation,
                epoch,
                ProviderError("Unable to process local Chess.com synchronization."),
            )

    async def _failure(self, generation: UUID, epoch: int, error: ProviderError) -> None:
        def fail(state: State) -> None:
            now = int(time())
            state.status = "failed"
            state.finished_at = now
            state.error = str(error)
            state.current_month = None
            state.failure_count += 1
            if error.kind in {"network", "rate_limit"}:
                state.status = "retry"
                backoff = min(900, 30 * 2 ** min(state.failure_count - 1, 5))
                state.retry_at = max(now + backoff, error.retry_after or now)

        try:
            await self._change(generation, epoch, fail)
        except Interrupted:
            pass
        except SQLAlchemyError:
            logger.exception("Could not save Chess.com error status.")

    async def _sync(self, account: Account, epoch: int) -> None:
        state, generation = account.state, account.generation
        cached = state.index
        months, response = await self.client.archive_index(
            account.username, Cache(cached.etag, cached.modified, cached.fresh_until)
        )
        if months is None:
            months = cached.months
        if not response.forget_cache:
            index = IndexState(months=months, **asdict(response.cache))
        else:
            index = IndexState()

        def apply_index(value: State) -> None:
            value.index = index

        await self._change(generation, epoch, apply_index)
        checked = await self.db(
            lambda connection: self.repo.archive_state(connection, account.profile_id), epoch=epoch
        )
        selected = _archive_window(account, months, checked, datetime.now(UTC).date())
        limit_reached = (
            not state.initial_complete and state.initial_selected >= account.filters.count
        )
        for month in selected[:MAX_MONTHS_PER_JOB]:
            if limit_reached:
                break

            limit_reached = await self._sync_month(account, epoch, month, checked.get(month))
        partial = len(selected) > MAX_MONTHS_PER_JOB and not limit_reached

        def complete(value: State) -> None:
            now = int(time())
            value.current_month = None
            value.finished_at = now
            value.failure_count = 0
            value.status = "retry" if partial else "completed"
            if partial:
                value.retry_at = now + 10
            else:
                value.succeeded_at = now
                value.initial_complete = True
                value.known_months = months

        await self._change(generation, epoch, complete)

    async def _sync_month(
        self,
        account: Account,
        epoch: int,
        month: str,
        archive: Archive | None,
    ) -> bool:
        generation = account.generation
        limit_reached = False

        def set_month(value: State) -> None:
            value.current_month = month

        current = await self._change(generation, epoch, set_month)
        records, answer = await self.client.archive(
            current.username, month, archive.cache if archive else Cache()
        )
        if records is not None:
            observations = await to_thread.run_sync(
                partial(
                    prepare,
                    records,
                    current.username,
                    current.profile_id,
                    month,
                    filters=current.filters,
                    state=current.state,
                )
            )
            for start in range(0, len(observations), BATCH_SIZE):
                group = observations[start : start + BATCH_SIZE]
                limit_reached = await self.db(
                    partial(
                        apply_batch,
                        self.repo,
                        generation=generation,
                        month=month,
                        observations=group,
                    ),
                    write=True,
                    epoch=epoch,
                )
                if limit_reached:
                    break

        def finish_month(connection: sa.Connection) -> None:
            result = self.repo.current(connection, generation)
            result.state.progress.archives_checked += 1
            self.repo.mark_archive(connection, result.profile_id, month, answer.cache)
            if current.state.initial_complete:
                # Checkpoint newly listed months individually across retries and bounded jobs.
                result.state.known_months = sorted({*result.state.known_months, month})
            self.repo.save_state(connection, generation, result.state)

        await self.db(finish_month, write=True, epoch=epoch)
        return limit_reached

    async def reviews(self, offset: int, limit: int, identity: UUID | None = None) -> list[Review]:
        return await self.db(
            lambda connection: review_rows(self.repo, connection, offset, limit, review_id=identity)
        )

    async def decide(self, identity: UUID, decision: ReviewDecision) -> UUID | None:
        return await self.db(
            lambda connection: resolve(self.repo, connection, identity, decision), write=True
        )

    async def delete_game(self, identity: UUID) -> None:
        def remove(connection: sa.Connection) -> None:
            source = self.repo.games.sources.c
            exists = connection.scalar(
                sa.select(source.id)
                .where(source.game_id == identity, source.provider == "chess_com")
                .limit(1)
            )
            if exists is None:
                raise Conflict("The selected game has no Chess.com source.")
            self.repo.games.remove_game(connection, identity)

        await self.db(remove, write=True)

    async def suppressions(self, offset: int, limit: int) -> list[Suppression]:
        def read(connection: sa.Connection) -> list[Suppression]:
            table = self.repo.suppression
            rows = connection.execute(
                sa.select(table)
                .order_by(table.c.deleted_at.desc(), table.c.external_id)
                .offset(offset)
                .limit(limit)
            ).mappings()
            return [Suppression.model_validate(dict(row)) for row in rows]

        return await self.db(read)

    async def restore_game(self, identity: str) -> RestoreOutcome:
        epoch = self.epoch
        suppressed = await self.db(
            lambda connection: self.repo.suppressed(connection, identity), epoch=epoch
        )
        if suppressed is None or suppressed.username is None or suppressed.month is None:
            raise Conflict("This game has no recoverable Chess.com archive reference.")
        profile = await self.db(self.repo.profile_id, epoch=epoch)
        account = await self.db(self.repo.account, epoch=epoch)
        if account is not None and account.username == suppressed.username:
            if account.state.status == "reconfirmation_required":
                raise Conflict(RECONFIRM_ACCOUNT)
            account = await self._verify_account(account, epoch)
            if account.state.status == "reconfirmation_required":
                raise Conflict(RECONFIRM_ACCOUNT)
        records, _ = await self.client.archive(suppressed.username, suppressed.month, Cache())
        assert records is not None
        # The old source account can differ from the currently confirmed username.
        observations = await to_thread.run_sync(
            partial(
                prepare,
                records,
                suppressed.username,
                profile,
                suppressed.month,
                only=identity,
                filters=Filters(time_class=None, rating="any"),
            )
        )
        distinct = {observation.digest for observation in observations}
        if len(distinct) != 1 or observations[0].game is None:
            raise Conflict(
                "Chess.com no longer provides one valid observation of the deleted game."
            )

        def restore(connection: sa.Connection) -> RestoreOutcome:
            if account is not None and account.username == suppressed.username:
                self.repo.current(connection, account.generation)
            if self.repo.suppressed(connection, identity) != suppressed:
                raise Conflict("The deletion record changed. Try again.")
            outcome = ingest(self.repo, connection, profile, observations[0], restore=True)
            if outcome != "imported" and outcome != "linked" and outcome != "review":
                raise Conflict("The game cannot be restored.")
            connection.execute(
                self.repo.suppression.delete().where(
                    self.repo.suppression.c.external_id == identity
                )
            )
            return outcome

        return await self.db(restore, write=True, epoch=epoch)
