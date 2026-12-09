import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from functools import partial
from time import time, time_ns
from typing import Literal
from uuid import UUID

from anyio import to_thread
from sqlalchemy import Connection, func, select
from sqlalchemy.exc import SQLAlchemyError

from backend.core.restore_gate import RestoreGate
from backend.modules.games.lichess.client import LichessClient, Line, Player, timestamp
from backend.modules.games.lichess.game import observe
from backend.modules.games.lichess.models import (
    Account,
    Confirmation,
    Filters,
    Progress,
    RecordError,
    State,
    Status,
    Suppression,
)
from backend.modules.games.lichess.repository import Repository
from backend.modules.games.online_models import RestoreOutcome, Review, ReviewDecision
from backend.modules.games.online_reconcile import (
    MAX_ERRORS,
    Observation,
    ingest,
    pending_count,
    resolve,
    review_rows,
)
from backend.modules.games.online_repository import Conflict, Interrupted
from backend.modules.games.online_runtime import ProviderError, SyncRuntime

logger = logging.getLogger(__name__)
BATCH_SIZE = 20
DAY_MS = 86_400_000
OVERLAP_MS = 7 * DAY_MS
HISTORY_WINDOW_MS = 30 * DAY_MS
RECONFIRM = "The Lichess account identity changed. Confirm the account again."
ScanMode = Literal["initial", "recent", "historical"]


def _day_ms(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp()) * 1000


class Lichess(SyncRuntime[Repository]):
    def __init__(self, repo: Repository, client: LichessClient, gate: RestoreGate) -> None:
        super().__init__(repo, gate)
        self.client = client
        self.confirming = asyncio.Lock()

    async def status(self) -> Status:
        def read(connection: Connection) -> Status:
            return Status(
                account=self.repo.account(connection),
                pending_reviews=pending_count(self.repo, connection),
                suppressed_games=connection.scalar(
                    select(func.count()).select_from(self.repo.suppression)
                )
                or 0,
            )

        return await self.db(read)

    async def configure(self, selection: Confirmation) -> Account:
        async with self.confirming:
            epoch = self.epoch
            await self.db(self.repo.profile_id, epoch=epoch)
            # Release the serial HTTP connection before validating a new configuration.
            if self.task is not None and not self.task.done():
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            player = await self.client.player(selection.username)
            return await self.db(
                lambda connection: self.repo.configure(connection, player, selection.filters),
                write=True,
                epoch=epoch,
            )

    async def filters(self, filters: Filters) -> Account:
        def write(connection: Connection) -> Account:
            account = self.repo.account(connection)
            if account is None:
                raise Conflict("Confirm a Lichess account first.")
            return self.repo.change_filters(connection, account, filters)

        return await self.db(write, write=True)

    async def start(self) -> None:
        epoch = self.epoch
        account = await self.db(self.repo.account, epoch=epoch)
        if account is None:
            raise Conflict("Confirm a Lichess account first.")
        if self._active() or self.confirming.locked():
            raise Conflict("Lichess synchronization is already running.")
        if account.state.status == "reconfirmation_required":
            raise Conflict(RECONFIRM)
        if account.state.retry_at is not None and account.state.retry_at > int(time()):
            raise Conflict("Lichess synchronization is waiting for its retry time.")
        self.task = asyncio.create_task(self._run(account, epoch))

    async def serve(self, stop: asyncio.Event) -> None:
        async def schedule(startup: bool) -> None:
            epoch = self.epoch
            account = await self.db(self.repo.account, epoch=epoch)
            if (
                account is not None
                and not self._active()
                and not self.confirming.locked()
                and account.state.should_resume(
                    startup=startup and account.filters.startup, now=int(time())
                )
            ):
                self.task = asyncio.create_task(self._run(account, epoch))

        await self._supervise(stop, schedule, self.client.close)

    async def _change(
        self, generation: UUID, epoch: int, update: Callable[[State], None]
    ) -> Account:
        def write(connection: Connection) -> Account:
            account = self.repo.current(connection, generation)
            update(account.state)
            self.repo.save(connection, account)
            return account

        return await self.db(write, write=True, epoch=epoch)

    async def _run(self, account: Account, epoch: int) -> None:
        generation = account.generation

        def begin(state: State) -> None:
            now = int(time())
            if state.status not in {"running", "interrupted", "retry"}:
                state.progress = Progress()
                state.started_at = now
            state.started_at = state.started_at or now
            state.status = "running"
            state.retry_at = None
            state.error = None
            state.finished_at = None
            if state.scan_until_ms is None:
                today = time_ns() // 1_000_000
                upper = (
                    _day_ms(account.filters.until) + DAY_MS - 1 if account.filters.until else today
                )
                state.scan_until_ms = min(today, upper)

        try:
            account = await self._change(generation, epoch, begin)
            player = await self.client.player(account.username)
            if (player.id, player.created_at_ms) != (account.player_id, account.created_at_ms):

                def blocked(state: State) -> None:
                    state.status = "reconfirmation_required"
                    state.error = RECONFIRM
                    state.finished_at = int(time())

                await self._change(generation, epoch, blocked)
                return
            await self.db(lambda connection: self.repo.current(connection, generation), epoch=epoch)
            await self._synchronize(account, player, epoch)
        except asyncio.CancelledError:

            def interrupted(state: State) -> None:
                state.status = "interrupted"
                state.finished_at = int(time())

            await self._finalize_change(generation, epoch, interrupted)
            raise
        except Interrupted:
            return
        except ProviderError as error:
            failure = error
            await self._finalize_change(
                generation, epoch, lambda state: state.fail(failure, int(time()))
            )
        except (SQLAlchemyError, ValueError):
            logger.exception("Lichess synchronization failed.")
            failure = ProviderError("Unable to process local Lichess synchronization.")
            await self._finalize_change(
                generation, epoch, lambda state: state.fail(failure, int(time()))
            )

    async def _finalize_change(
        self, generation: UUID, epoch: int, update: Callable[[State], None]
    ) -> None:
        try:
            await self._change(generation, epoch, update)
        except Interrupted:
            pass
        except SQLAlchemyError:
            logger.exception("Could not save Lichess synchronization state.")

    async def _synchronize(self, account: Account, player: Player, epoch: int) -> None:
        state, filters = account.state, account.filters
        upper = state.scan_until_ms
        assert upper is not None
        requested_lower = _day_ms(filters.since) if filters.since else 0
        history_before = None
        if state.watermark_ms is not None:
            recent_lower = max(
                requested_lower, state.watermark_ms - OVERLAP_MS, state.initial_floor_ms or 0
            )
            lower = max(recent_lower, state.cursor_ms or 0)
            if lower <= upper:
                await self._scan(account, player, epoch, lower, upper, mode="recent")
            history_floor = max(requested_lower, account.created_at_ms, state.initial_floor_ms or 0)
            history_before = await self._scan_history(
                account, player, epoch, floor=history_floor, recent_lower=recent_lower
            )
        else:
            if state.cursor_ms is not None:
                upper = min(upper, state.cursor_ms)
            if requested_lower <= upper:
                await self._scan(account, player, epoch, requested_lower, upper, mode="initial")

        def finish(value: State) -> None:
            value.status = "completed"
            value.finished_at = value.succeeded_at = int(time())
            value.failure_count = 0
            value.watermark_ms = max(value.watermark_ms or 0, value.scan_until_ms or 0)
            value.cursor_ms = None
            value.scan_until_ms = None
            value.selected_ids = []
            value.history_before_ms = history_before
            value.history_cursor_ms = None

        await self._change(account.generation, epoch, finish)

    async def _scan_history(
        self, account: Account, player: Player, epoch: int, *, floor: int, recent_lower: int
    ) -> int | None:
        state = account.state
        before = state.history_before_ms if state.history_before_ms is not None else recent_lower
        if before <= floor:
            return None
        lower = max(floor, before - HISTORY_WINDOW_MS)
        if state.history_before_ms is None:
            # Pin the window before reading it so a retry uses the same exclusive boundary.
            await self._change(
                account.generation, epoch, lambda value: setattr(value, "history_before_ms", before)
            )
        await self._scan(
            account,
            player,
            epoch,
            max(lower, state.history_cursor_ms or 0),
            before - 1,
            mode="historical",
        )
        return lower if lower > floor else None

    async def _scan(
        self,
        account: Account,
        player: Player,
        epoch: int,
        lower: int,
        upper: int,
        *,
        mode: ScanMode,
    ) -> None:
        initial = mode == "initial"
        cursor = "history_cursor_ms" if mode == "historical" else "cursor_ms"
        previous: int | None = None
        lines: list[Line] = []

        async def persist() -> bool:
            observations = await to_thread.run_sync(
                lambda: [
                    observe(line, account.profile_id, player, account.filters) for line in lines
                ]
            )
            return await self.db(
                partial(self._apply, account.generation, observations, mode=mode),
                write=True,
                epoch=epoch,
            )

        if initial and len(account.state.selected_ids) >= account.filters.count:
            return
        async with self.client.games(
            account.username, account.filters, lower=lower, upper=upper, ascending=not initial
        ) as records:
            async for line in records:
                stamp = timestamp(line.data.get("createdAt")) if line.data is not None else None
                if stamp is not None:
                    if not lower <= stamp <= upper:
                        # Old ranges below the documented API minimum are filtered locally.
                        continue
                    if previous is not None and (
                        (initial and stamp > previous) or (not initial and stamp < previous)
                    ):
                        await self._change(
                            account.generation,
                            epoch,
                            lambda value: setattr(value, cursor, None),
                        )
                        raise ProviderError(
                            "Lichess stream violated the requested timestamp order."
                        )
                    previous = stamp
                lines.append(line)
                if len(lines) >= BATCH_SIZE:
                    if await persist():
                        return
                    lines.clear()
            if lines:
                await persist()

    def _apply(
        self,
        generation: UUID,
        observations: list[Observation],
        connection: Connection,
        *,
        mode: ScanMode,
    ) -> bool:
        account = self.repo.current(connection, generation)
        state, progress = account.state, account.state.progress
        initial = mode == "initial"
        selected = set(state.selected_ids)
        for item in observations:
            progress.scanned += 1
            if item.error:
                if item.unsupported:
                    progress.unsupported += 1
                else:
                    progress.malformed += 1
                if len(progress.errors) < MAX_ERRORS:
                    progress.errors.append(
                        RecordError(
                            record=item.ordinal, external_id=item.identity, reason=item.error
                        )
                    )
            outcome = ingest(self.repo, connection, account.profile_id, item)
            if outcome:
                setattr(progress, outcome, getattr(progress, outcome) + 1)
            if item.game is not None and outcome in {"imported", "linked", "review"}:
                warnings = (item.game.primary_source.source_metadata or {}).get("warnings")
                if isinstance(warnings, list):
                    for warning in warnings:
                        if isinstance(warning, str):
                            progress.warnings += 1
                            if len(progress.record_warnings) < MAX_ERRORS:
                                progress.record_warnings.append(
                                    RecordError(
                                        record=item.ordinal,
                                        external_id=item.identity,
                                        reason=warning,
                                    )
                                )
            if item.end is not None:
                if mode == "historical":
                    state.history_cursor_ms = item.end
                else:
                    state.cursor_ms = item.end
            if (
                initial
                and item.game is not None
                and item.identity is not None
                and item.identity not in selected
            ):
                state.selected_ids.append(item.identity)
                selected.add(item.identity)
                if len(selected) >= account.filters.count:
                    state.initial_floor_ms = item.end
                    break
        self.repo.save(connection, account)
        return initial and len(selected) >= account.filters.count

    async def reviews(self, offset: int, limit: int, identity: UUID | None = None) -> list[Review]:
        return await self.db(
            lambda connection: review_rows(self.repo, connection, offset, limit, review_id=identity)
        )

    async def decide(self, identity: UUID, decision: ReviewDecision) -> UUID | None:
        return await self.db(
            lambda connection: resolve(self.repo, connection, identity, decision), write=True
        )

    async def delete_game(self, identity: UUID) -> None:
        def remove(connection: Connection) -> None:
            source = self.repo.games.sources.c
            exists = connection.scalar(
                select(source.id)
                .where(source.game_id == identity, source.provider == "lichess")
                .limit(1)
            )
            if exists is None:
                raise Conflict("The selected game has no Lichess source.")
            self.repo.games.remove_game(connection, identity)

        await self.db(remove, write=True)

    async def suppressions(self, offset: int, limit: int) -> list[Suppression]:
        def read(connection: Connection) -> list[Suppression]:
            table = self.repo.suppression
            rows = connection.execute(
                select(table)
                .order_by(table.c.deleted_at.desc(), table.c.external_id)
                .offset(offset)
                .limit(limit)
            ).mappings()
            return [Suppression.model_validate(row) for row in rows]

        return await self.db(read)

    async def restore_game(self, identity: str) -> RestoreOutcome:
        epoch = self.epoch
        suppression = await self.db(
            lambda connection: self.repo.suppressed(connection, identity), epoch=epoch
        )
        if (
            suppression is None
            or not suppression.username
            or not suppression.player_id
            or suppression.account_created_at_ms is None
        ):
            raise Conflict("This game has no recoverable Lichess account reference.")
        profile = await self.db(self.repo.profile_id, epoch=epoch)
        player = await self.client.player(suppression.username)
        if (player.id, player.created_at_ms) != (
            suppression.player_id,
            suppression.account_created_at_ms,
        ):
            raise Conflict("The historical Lichess account identity no longer matches.")
        raw = await self.client.game(identity)
        observation = await to_thread.run_sync(
            observe, Line(1, raw), profile, player, Filters(time_class=None, rating="any")
        )
        if observation.identity != identity or observation.game is None:
            raise Conflict(observation.error or "Lichess did not return the suppressed game ID.")

        def restore(connection: Connection) -> RestoreOutcome:
            if self.repo.suppressed(connection, identity) != suppression:
                raise Conflict("The deletion record changed. Try again.")
            outcome = ingest(self.repo, connection, profile, observation, restore=True)
            if outcome != "imported" and outcome != "linked" and outcome != "review":
                raise Conflict("The game cannot be restored.")
            table = self.repo.suppression
            connection.execute(table.delete().where(table.c.external_id == identity))
            return outcome

        return await self.db(restore, write=True, epoch=epoch)
