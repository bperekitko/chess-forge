import hashlib
import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import JSON, Column, Connection, Engine, MetaData, Table, Uuid, false, func, select

from backend.database.connection import write_transaction
from backend.modules.games.models import Color, Game, GameSource, Move, Provider


def content_key(initial_fen: str, moves: Sequence[Move]) -> str:
    content = json.dumps([initial_fen, [move.uci for move in moves]], separators=(",", ":"))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class GameMatch:
    id: UUID
    content_key: str | None
    user_color: Color | None
    white_name: str | None
    black_name: str | None
    played_on: date | None
    started_at_ms: int | None
    result: str | None
    white_rating: int | None
    black_rating: int | None
    rated: bool | None
    time_control: str | None
    initial_clock_ms: int | None
    increment_ms: int | None
    termination: str | None
    opening: str | None
    eco: str | None
    pending: bool = False
    source_pgn: str | None = None


class GameStore:
    """Persist validated game records. Importers decide which sources refer to the same game."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        metadata = MetaData()
        self.games = Table(
            "game",
            metadata,
            Column("id", Uuid(), primary_key=True),
            Column("profile_id", Uuid(), nullable=False),
            Column("primary_source_id", Uuid(), nullable=False),
            autoload_with=engine,
            resolve_fks=False,
        )
        self.sources = Table(
            "game_source",
            metadata,
            Column("id", Uuid(), primary_key=True),
            Column("game_id", Uuid(), nullable=False),
            Column("source_metadata", JSON(none_as_null=True)),
            autoload_with=engine,
            resolve_fks=False,
        )
        self.moves = Table(
            "game_move",
            metadata,
            Column("game_id", Uuid(), primary_key=True),
            autoload_with=engine,
            resolve_fks=False,
        )

    def create(self, game: Game) -> None:
        with self.engine.begin() as connection:
            self.insert_game(connection, game)

    @contextmanager
    def import_transaction(self) -> Iterator[Connection]:
        with write_transaction(self.engine) as connection:
            # Reserve the SQLite write lock before reading identity candidates or checkpoints.
            connection.execute(self.games.update().where(false()).values(id=self.games.c.id))
            yield connection

    def insert_game(self, connection: Connection, game: Game) -> None:
        connection.execute(
            self.games.insert().values(
                **game.model_dump(exclude={"primary_source", "additional_sources", "moves"}),
                primary_source_id=game.primary_source.id,
                content_key=(
                    content_key(game.initial_fen, game.moves)
                    if game.initial_fen is not None
                    else None
                ),
            )
        )
        connection.execute(
            self.sources.insert(),
            [
                {"game_id": game.id, **source.model_dump()}
                for source in (game.primary_source, *game.additional_sources)
            ],
        )
        if game.moves:
            connection.execute(
                self.moves.insert(),
                [{"game_id": game.id, **move.model_dump()} for move in game.moves],
            )

    def get(self, game_id: UUID) -> Game | None:
        # The SQLite engine disables DBAPI autocommit. The first SELECT pins the WAL snapshot.
        with self.engine.begin() as connection:
            return self.read_game(connection, game_id)

    def read_game(self, connection: Connection, game_id: UUID) -> Game | None:
        row = (
            connection.execute(select(self.games).where(self.games.c.id == game_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None

        move_columns = [
            column for column in self.moves.c if column.name not in {"game_id", "previous_ply"}
        ]
        moves = connection.execute(
            select(*move_columns).where(self.moves.c.game_id == game_id).order_by(self.moves.c.ply)
        ).mappings()
        source_columns = [
            column
            for column in self.sources.c
            if column.name != "game_id" and column.computed is None
        ]
        sources = connection.execute(
            select(*source_columns)
            .where(self.sources.c.game_id == game_id)
            .order_by(self.sources.c.recorded_at_ms, self.sources.c.id)
        ).mappings()
        values = dict(row)
        values.pop("content_key")
        primary_id = values.pop("primary_source_id")
        sources_by_id = {
            source["id"]: GameSource.model_validate(dict(source)) for source in sources
        }
        return Game(
            **values,
            primary_source=sources_by_id.pop(primary_id),
            additional_sources=tuple(sources_by_id.values()),
            moves=tuple(Move.model_validate(dict(move)) for move in moves),
        )

    def add_source(self, game_id: UUID, source: GameSource) -> None:
        with self.engine.begin() as connection:
            self.insert_source(connection, game_id, source)

    def insert_source(self, connection: Connection, game_id: UUID, source: GameSource) -> None:
        connection.execute(self.sources.insert().values(game_id=game_id, **source.model_dump()))

    def import_matches(
        self,
        connection: Connection,
        profile_id: UUID,
        game_keys: set[str],
        source_ids: set[str],
        *,
        limit: int,
    ) -> tuple[dict[str, list[GameMatch]], dict[str, GameMatch]]:
        # The importer bounds the batch below SQLite's parameter limit.
        game = self.games.c
        columns = (
            game.id,
            game.content_key,
            game.user_color,
            game.white_name,
            game.black_name,
            game.played_on,
            game.started_at_ms,
            game.result,
            game.white_rating,
            game.black_rating,
            game.rated,
            game.time_control,
            game.initial_clock_ms,
            game.increment_ms,
            game.termination,
            game.opening,
            game.eco,
        )
        matches: dict[str, list[GameMatch]] = {}
        ranked = (
            select(
                *columns,
                func.row_number()
                .over(partition_by=game.content_key, order_by=game.id)
                .label("position"),
            )
            .where(game.profile_id == profile_id, game.content_key.in_(game_keys))
            .subquery()
        )
        for row in connection.execute(
            select(*(ranked.c[column.name] for column in columns))
            .where(ranked.c.position <= limit)
            .order_by(ranked.c.content_key, ranked.c.position)
        ).mappings():
            matches.setdefault(row["content_key"], []).append(GameMatch(**row))

        source = self.sources.c
        known = {
            row["external_id"]: GameMatch(
                **{key: value for key, value in row.items() if key != "external_id"}
            )
            for row in connection.execute(
                select(source.external_id, source.original_pgn.label("source_pgn"), *columns)
                .select_from(self.sources.join(self.games, source.game_id == game.id))
                .where(source.provider == "pgn", source.external_id.in_(source_ids))
            ).mappings()
        }
        return matches, known

    def find_by_source(self, provider: Provider, external_id: str) -> UUID | None:
        with self.engine.connect() as connection:
            return connection.execute(
                select(self.sources.c.game_id).where(
                    self.sources.c.provider == provider, self.sources.c.external_id == external_id
                )
            ).scalar_one_or_none()

    def find_content_candidates(
        self, profile_id: UUID, initial_fen: str, moves: Sequence[Move]
    ) -> list[UUID]:
        """Return candidates only. Repeated main lines can belong to distinct games."""
        with self.engine.connect() as connection:
            return list(
                connection.scalars(
                    select(self.games.c.id)
                    .where(
                        self.games.c.profile_id == profile_id,
                        self.games.c.content_key == content_key(initial_fen, moves),
                    )
                    .order_by(self.games.c.id)
                )
            )

    def set_notes(self, game_id: UUID, notes: str | None) -> bool:
        with self.engine.begin() as connection:
            result = connection.execute(
                self.games.update().where(self.games.c.id == game_id).values(notes=notes)
            )
            return result.rowcount == 1

    def set_diagnostic_inclusion(self, game_id: UUID, *, included: bool) -> bool:
        with self.engine.begin() as connection:
            result = connection.execute(
                self.games.update()
                .where(self.games.c.id == game_id)
                .values(included_in_diagnostics=included)
            )
            return result.rowcount == 1

    def delete(self, game_id: UUID) -> bool:
        with self.engine.begin() as connection:
            return self.remove_game(connection, game_id)

    def remove_game(self, connection: Connection, game_id: UUID) -> bool:
        result = connection.execute(self.games.delete().where(self.games.c.id == game_id))
        return result.rowcount == 1
