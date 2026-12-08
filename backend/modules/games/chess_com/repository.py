from dataclasses import dataclass
from time import time
from uuid import UUID, uuid4

from pydantic import JsonValue
from sqlalchemy import (
    JSON,
    Column,
    Connection,
    MetaData,
    Table,
    Uuid,
    and_,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.dialects.sqlite import insert

from backend.modules.games.chess_com.client import Cache, Player, game_urls
from backend.modules.games.chess_com.models import (
    Account,
    Candidate,
    Filters,
    ReviewReason,
    State,
    Suppression,
)
from backend.modules.games.models import Game
from backend.modules.games.store import GameStore, content_key
from backend.modules.profile.store import ProfileStore


class Conflict(ValueError):
    pass


class Interrupted(Exception):
    pass


@dataclass(frozen=True)
class Archive:
    checked_at: int
    cache: Cache


class Repository:
    def __init__(self, games: GameStore, profiles: ProfileStore) -> None:
        self.games = games
        self.profiles = profiles
        self.engine = games.engine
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
        self.reviews = Table(
            "chess_com_review",
            metadata,
            Column("id", Uuid(), primary_key=True),
            Column("profile_id", Uuid(), nullable=False),
            Column("game", JSON(none_as_null=True)),
            Column("observation", JSON(none_as_null=True)),
            autoload_with=self.engine,
            resolve_fks=False,
        )
        self.suppression = Table("chess_com_suppression", metadata, autoload_with=self.engine)

    def profile_id(self, connection: Connection) -> UUID:
        if self.profiles.read(connection) is not None:
            identity = connection.scalar(select(self.profiles.profiles.c.id))
            if isinstance(identity, UUID):
                return identity
        raise Conflict("Complete local profile setup before configuring Chess.com.")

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
            state=State(),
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
            state = State()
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

    def exact(
        self, connection: Connection, external_id: str
    ) -> tuple[UUID, dict[str, JsonValue] | None] | None:
        source = self.games.sources.c
        row = connection.execute(
            select(source.game_id, source.source_metadata).where(
                source.provider == "chess_com", source.external_id == external_id
            )
        ).one_or_none()
        return (row.game_id, row.source_metadata) if row is not None else None

    def candidates(self, connection: Connection, game: Game, external_id: str) -> list[Candidate]:
        assert game.initial_fen is not None
        key = content_key(game.initial_fen, game.moves)
        direct = self._linked_ids(connection, game.profile_id, external_id)
        table = self.games.games.c
        source = self.games.sources.c
        different_id = (
            select(source.id)
            .where(
                source.game_id == table.id,
                source.provider == "chess_com",
                source.external_id != external_id,
            )
            .exists()
        )
        weak = [
            table.content_key == key,
            ~different_id,
            or_(
                table.white_name.is_(None),
                func.lower(func.trim(table.white_name)) == (game.white_name or "").casefold(),
            ),
            or_(
                table.black_name.is_(None),
                func.lower(func.trim(table.black_name)) == (game.black_name or "").casefold(),
            ),
        ]
        if game.played_on is not None:
            weak.append(or_(table.played_on.is_(None), table.played_on == game.played_on))
        rows = connection.execute(
            select(
                table.id,
                table.content_key,
                table.user_color,
                table.white_name,
                table.black_name,
                table.played_on,
                table.started_at_ms,
                table.result,
                table.white_rating,
                table.black_rating,
                table.rated,
                table.time_class,
                table.time_control,
                table.termination,
                table.opening,
                table.eco,
                table.ended_at_ms,
                different_id.label("different_id"),
            )
            .where(
                table.profile_id == game.profile_id,
                or_(table.id.in_(direct), and_(*weak)),
            )
            .order_by(table.id.in_(direct).desc(), table.id)
            .limit(51)
        ).mappings()
        candidates = []
        for row in rows:
            verified = row["id"] in direct
            blockers = []
            if row["content_key"] != key:
                blockers.append("moves")
            if row["user_color"] != game.user_color:
                blockers.append("user_color")
            if row["different_id"]:
                blockers.append("source_identity")
            for field in ("white_name", "black_name", "played_on", "started_at_ms", "result"):
                left, right = row[field], getattr(game, field)
                if isinstance(left, str) and isinstance(right, str):
                    left, right = left.casefold().strip(), right.casefold().strip()
                if left is not None and right is not None and left != right:
                    blockers.append(field)
            if not verified and any(
                blocked in blockers for blocked in ("white_name", "black_name", "played_on")
            ):
                continue
            conflicts = [
                field
                for field in (
                    "white_rating",
                    "black_rating",
                    "rated",
                    "time_class",
                    "time_control",
                    "termination",
                    "opening",
                    "eco",
                    "ended_at_ms",
                )
                if row[field] is not None
                and getattr(game, field) is not None
                and row[field] != getattr(game, field)
            ]
            candidates.append(
                Candidate(
                    game_id=row["id"],
                    verified_url=verified,
                    blockers=blockers,
                    metadata_conflicts=conflicts,
                )
            )
        return candidates

    def _linked_ids(self, connection: Connection, profile_id: UUID, external_id: str) -> set[UUID]:
        source, game = self.games.sources.c, self.games.games.c
        urls = game_urls(external_id)
        return set(
            connection.scalars(
                select(source.game_id)
                .join(self.games.games, source.game_id == game.id)
                .where(
                    source.provider != "chess_com",
                    game.profile_id == profile_id,
                    or_(
                        source.source_url.in_(urls),
                        func.json_extract(
                            source.source_metadata, literal_column("'$.tags.Link'")
                        ).in_(urls),
                        func.json_extract(
                            source.source_metadata, literal_column("'$.tags.Site'")
                        ).in_(urls),
                    ),
                )
                .distinct()
                .limit(51)
            )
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

    def has_review(
        self, connection: Connection, profile_id: UUID, external_id: str, fingerprint: str
    ) -> bool:
        review = self.reviews.c
        return (
            connection.scalar(
                select(review.id).where(
                    review.profile_id == profile_id,
                    review.external_id == external_id,
                    review.fingerprint == fingerprint,
                )
            )
            is not None
        )

    def add_review(
        self,
        connection: Connection,
        profile_id: UUID,
        external_id: str,
        fingerprint: str,
        reason: ReviewReason,
        *,
        game: Game | None = None,
        observation: dict[str, JsonValue] | None = None,
        note: str | None = None,
        reopen: bool = False,
    ) -> bool:
        values = {
            "reason": reason,
            "details": {"note": note},
            "game": game.model_dump(mode="json") if game else None,
            "observation": observation,
            "created_at": int(time()),
            "resolution": None,
        }
        claim = insert(self.reviews).values(
            id=uuid4(),
            profile_id=profile_id,
            external_id=external_id,
            fingerprint=fingerprint,
            **values,
        )
        key = ["profile_id", "external_id", "fingerprint"]
        if reopen:
            claim = claim.on_conflict_do_update(index_elements=key, set_=values)
        else:
            claim = claim.on_conflict_do_nothing(index_elements=key)
        result = connection.execute(claim)
        return result.rowcount == 1
