from dataclasses import dataclass
from time import time
from uuid import UUID, uuid4

from sqlalchemy import Column, Connection, MetaData, Table, Uuid, select
from sqlalchemy.dialects.sqlite import insert

from backend.modules.games.chess_com.client import Cache, Player, game_urls
from backend.modules.games.chess_com.models import (
    ARCHIVE_PARSER_REVISION,
    Account,
    Filters,
    State,
    Suppression,
)
from backend.modules.games.online_repository import Conflict as Conflict
from backend.modules.games.online_repository import Interrupted as Interrupted
from backend.modules.games.online_repository import OnlineRepository
from backend.modules.games.store import GameStore
from backend.modules.profile.store import ProfileStore


@dataclass(frozen=True)
class Archive:
    checked_at: int
    cache: Cache


class Repository(OnlineRepository):
    def __init__(self, games: GameStore, profiles: ProfileStore) -> None:
        super().__init__(games, profiles, provider="chess_com", label="Chess.com", urls=game_urls)
        metadata = MetaData()
        self.accounts = Table(
            "chess_com_account",
            metadata,
            Column("profile_id", Uuid(), primary_key=True),
            Column("generation", Uuid(), nullable=False),
            autoload_with=self.engine,
            resolve_fks=False,
        )
        self.archives = Table(
            "chess_com_archive",
            metadata,
            Column("profile_id", Uuid(), primary_key=True),
            autoload_with=self.engine,
            resolve_fks=False,
        )

    def account(self, connection: Connection) -> Account | None:
        data = connection.execute(select(self.accounts)).mappings().one_or_none()
        return Account.model_validate(dict(data)) if data is not None else None

    def current(self, connection: Connection, generation: UUID) -> Account:
        account = self.account(connection)
        if (
            account is None
            or account.generation != generation
            or account.state.status == "reconfirmation_required"
        ):
            raise Interrupted
        return account

    def configure(self, connection: Connection, player: Player, filters: Filters) -> Account:
        self.games.lock_for_import(connection)
        identity = self.profile_id(connection)
        current = self.account(connection)
        if (
            current is not None
            and current.player_id == player.id
            and current.username == player.username
        ):
            changed = self.change_filters(connection, current, filters)
            if changed.state.status == "reconfirmation_required":
                previous_generation = changed.generation
                changed.generation = uuid4()
                changed.state.status = "completed" if changed.state.initial_complete else "idle"
                changed.state.error = None
                changed.state.failure_count = 0
                changed.confirmed_at = int(time())
                connection.execute(
                    self.accounts.update()
                    .where(self.accounts.c.generation == previous_generation)
                    .values(**self._values(changed))
                )
            return changed
        account = Account(
            profile_id=identity,
            generation=uuid4(),
            player_id=player.id,
            username=player.username,
            confirmed_at=int(time()),
            filters=filters,
            state=State(archive_parser_revision=ARCHIVE_PARSER_REVISION),
        )
        if current is None:
            connection.execute(self.accounts.insert(), self._values(account))
        else:
            self._replace(connection, account)
        return account

    def change_filters(self, connection: Connection, account: Account, filters: Filters) -> Account:
        if filters == account.filters:
            return account
        # The startup switch has no effect on a completed selection or its cache.
        if filters.model_dump(exclude={"startup"}) == account.filters.model_dump(
            exclude={"startup"}
        ):
            changed = account.model_copy(update={"filters": filters})
            connection.execute(
                self.accounts.update()
                .where(self.accounts.c.profile_id == account.profile_id)
                .values(filters=filters.model_dump(mode="json"))
            )
        else:
            state = State(archive_parser_revision=ARCHIVE_PARSER_REVISION)
            if account.state.status == "reconfirmation_required":
                state.status = account.state.status
                state.error = account.state.error
                state.finished_at = account.state.finished_at
            changed = account.model_copy(
                update={
                    "filters": filters,
                    "state": state,
                    "generation": uuid4(),
                }
            )
            self._replace(connection, changed)
        return changed

    @staticmethod
    def _values(account: Account) -> dict[str, object]:
        return {
            **account.model_dump(exclude={"state", "filters"}),
            "state": account.state.model_dump(mode="json"),
            "filters": account.filters.model_dump(mode="json"),
        }

    def _replace(self, connection: Connection, account: Account) -> None:
        connection.execute(
            self.archives.delete().where(self.archives.c.profile_id == account.profile_id)
        )
        connection.execute(
            self.accounts.update()
            .where(self.accounts.c.profile_id == account.profile_id)
            .values(**self._values(account))
        )

    def refresh_archive_parser(self, connection: Connection, generation: UUID) -> Account:
        account = self.current(connection, generation)
        if account.state.archive_parser_revision < ARCHIVE_PARSER_REVISION:
            # Old checkpoints may describe archives parsed by the previous policy.
            account.state = State(
                archive_parser_revision=ARCHIVE_PARSER_REVISION,
                status="running",
                started_at=account.state.started_at,
                succeeded_at=account.state.succeeded_at,
            )
            self._replace(connection, account)
        return account

    def save_state(self, connection: Connection, generation: UUID, state: State) -> None:
        rows = connection.execute(
            self.accounts.update()
            .where(self.accounts.c.generation == generation)
            .values(state=state.model_dump(mode="json"))
        )
        if rows.rowcount != 1:
            raise Interrupted

    def archive_state(self, connection: Connection, profile_id: UUID) -> dict[str, Archive]:
        rows = connection.execute(
            select(self.archives).where(self.archives.c.profile_id == profile_id)
        ).mappings()
        return {
            row["month"]: Archive(
                row["checked_at"], Cache(row["etag"], row["modified"], row["fresh_until"])
            )
            for row in rows
        }

    def mark_archive(
        self, connection: Connection, profile_id: UUID, month: str, cache: Cache
    ) -> None:
        values = {
            "checked_at": int(time()),
            "etag": cache.etag,
            "modified": cache.modified,
            "fresh_until": cache.fresh_until,
        }
        connection.execute(
            insert(self.archives)
            .values(profile_id=profile_id, month=month, **values)
            .on_conflict_do_update(index_elements=["profile_id", "month"], set_=values)
        )

    def suppressed(self, connection: Connection, external_id: str) -> Suppression | None:
        row = (
            connection.execute(
                select(self.suppression).where(self.suppression.c.external_id == external_id)
            )
            .mappings()
            .one_or_none()
        )
        return Suppression.model_validate(dict(row)) if row is not None else None
