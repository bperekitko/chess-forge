from time import time
from uuid import UUID, uuid4

from sqlalchemy import Column, Connection, MetaData, Table, Uuid, select

from backend.modules.games.lichess.client import Player, game_urls
from backend.modules.games.lichess.models import Account, Filters, State, Suppression
from backend.modules.games.online_repository import Interrupted, OnlineRepository
from backend.modules.games.store import GameStore
from backend.modules.profile.store import ProfileStore


class Repository(OnlineRepository):
    def __init__(self, games: GameStore, profiles: ProfileStore) -> None:
        super().__init__(games, profiles, provider="lichess", label="Lichess", urls=game_urls)
        self.accounts = Table(
            "lichess_account",
            MetaData(),
            Column("profile_id", Uuid(), primary_key=True),
            Column("generation", Uuid(), nullable=False),
            autoload_with=self.engine,
            resolve_fks=False,
        )

    def account(self, connection: Connection) -> Account | None:
        row = connection.execute(select(self.accounts)).mappings().one_or_none()
        return Account.model_validate(dict(row)) if row is not None else None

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
        profile = self.profile_id(connection)
        current = self.account(connection)
        if (
            current is not None
            and current.state.status != "reconfirmation_required"
            and (current.username, current.player_id, current.created_at_ms)
            == (player.username, player.id, player.created_at_ms)
        ):
            return self.change_filters(connection, current, filters)
        account = Account(
            profile_id=profile,
            generation=uuid4(),
            username=player.username,
            player_id=player.id,
            created_at_ms=player.created_at_ms,
            confirmed_at=int(time()),
            filters=filters,
            state=State(),
        )
        self.save(connection, account, new=current is None)
        return account

    def change_filters(self, connection: Connection, account: Account, filters: Filters) -> Account:
        if account.filters == filters:
            return account
        if filters.model_dump(exclude={"startup"}) != account.filters.model_dump(
            exclude={"startup"}
        ):
            state = State()
            if account.state.status == "reconfirmation_required":
                state.status = account.state.status
                state.finished_at = account.state.finished_at
                state.error = account.state.error
            account = account.model_copy(update={"generation": uuid4(), "state": state})
        account.filters = filters
        self.save(connection, account)
        return account

    def save(self, connection: Connection, account: Account, *, new: bool = False) -> None:
        values = {
            **account.model_dump(exclude={"state", "filters"}),
            "state": account.state.model_dump(mode="json"),
            "filters": account.filters.model_dump(mode="json"),
        }
        statement = (
            self.accounts.insert()
            if new
            else self.accounts.update().where(self.accounts.c.profile_id == account.profile_id)
        )
        connection.execute(statement.values(**values))

    def suppressed(self, connection: Connection, external_id: str) -> Suppression | None:
        row = self.suppression_row(connection, external_id)
        return Suppression.model_validate(row) if row is not None else None
