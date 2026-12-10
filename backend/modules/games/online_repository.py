from collections.abc import Callable
from time import time
from typing import Literal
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

from backend.modules.games.models import Game
from backend.modules.games.online_models import Candidate, ReviewReason
from backend.modules.games.store import GameStore, content_key
from backend.modules.profile.store import ProfileStore


class Conflict(ValueError):
    pass


class Interrupted(Exception):
    pass


class OnlineRepository:
    def __init__(
        self,
        games: GameStore,
        profiles: ProfileStore,
        *,
        provider: Literal["chess_com", "lichess"],
        label: str,
        urls: Callable[[str], tuple[str, ...]],
    ) -> None:
        self.games = games
        self.profiles = profiles
        self.engine = games.engine
        self.provider = provider
        self.label = label
        self.urls = urls
        metadata = MetaData()
        self.reviews = Table(
            f"{provider}_review",
            metadata,
            Column("id", Uuid(), primary_key=True),
            Column("profile_id", Uuid(), nullable=False),
            Column("game", JSON(none_as_null=True)),
            Column("observation", JSON(none_as_null=True)),
            autoload_with=self.engine,
            resolve_fks=False,
        )
        self.suppression = Table(f"{provider}_suppression", metadata, autoload_with=self.engine)

    def profile_id(self, connection: Connection) -> UUID:
        if self.profiles.read(connection) is not None:
            identity = connection.scalar(select(self.profiles.profiles.c.id))
            if isinstance(identity, UUID):
                return identity
        raise Conflict(f"Complete local profile setup before configuring {self.label}.")

    def exact(
        self, connection: Connection, external_id: str
    ) -> tuple[UUID, dict[str, JsonValue] | None] | None:
        source = self.games.sources.c
        row = connection.execute(
            select(source.game_id, source.source_metadata).where(
                source.provider == self.provider, source.external_id == external_id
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
                source.provider == self.provider,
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
                select(source.provider)
                .where(source.id == table.primary_source_id)
                .scalar_subquery()
                .label("primary_provider"),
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
                if (
                    field == "started_at_ms"
                    and self.provider == "lichess"
                    and verified
                    and row["primary_provider"] == "pgn"
                    and isinstance(right, int)
                ):
                    # The verified PGN URL identifies this occurrence. Its UTC tag has
                    # whole-second precision, whereas the Lichess creation time is in ms.
                    right = right // 1000 * 1000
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
                    can_link=not blockers and not (direct - {row["id"]}),
                    white=row["white_name"],
                    black=row["black_name"],
                    played_on=row["played_on"],
                    started_at_ms=row["started_at_ms"],
                    result=row["result"],
                    user_color=row["user_color"],
                    primary_provider=row["primary_provider"],
                )
            )
        return candidates

    def _linked_ids(self, connection: Connection, profile_id: UUID, external_id: str) -> set[UUID]:
        source, game = self.games.sources.c, self.games.games.c
        urls = self.urls(external_id)
        return set(
            connection.scalars(
                select(source.game_id)
                .join(self.games.games, source.game_id == game.id)
                .where(
                    source.provider != self.provider,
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

    def suppression_row(self, connection: Connection, external_id: str) -> object:
        return (
            connection.execute(
                select(self.suppression).where(self.suppression.c.external_id == external_id)
            )
            .mappings()
            .one_or_none()
        )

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
