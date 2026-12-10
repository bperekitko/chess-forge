import json
from dataclasses import dataclass
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import Connection, func, select

from backend.modules.games.models import Game
from backend.modules.games.online_models import Review, ReviewDecision, ReviewReason, SyncOutcome
from backend.modules.games.online_repository import Conflict, OnlineRepository

MAX_ERRORS = 100


@dataclass(frozen=True)
class Observation:
    ordinal: int
    identity: str | None = None
    end: int | None = None
    digest: str | None = None
    game: Game | None = None
    error: str | None = None
    unsupported: bool = False
    raw: dict[str, JsonValue] | None = None

    @property
    def key(self) -> tuple[int, str]:
        return self.end or 0, self.identity or ""


def ingest(
    repo: OnlineRepository,
    connection: Connection,
    profile_id: UUID,
    item: Observation,
    *,
    restore: bool = False,
) -> SyncOutcome | None:
    if item.identity is None or item.digest is None:
        return None
    if not restore and repo.suppression_row(connection, item.identity) is not None:
        return "suppressed"

    exact = repo.exact(connection, item.identity)
    if exact is not None:
        if restore:
            raise Conflict(f"This {repo.label} identifier already belongs to a game.")
        _, metadata = exact
        if metadata is not None and metadata.get("fingerprint") == item.digest:
            return "duplicate"
        return (
            "review"
            if repo.add_review(
                connection,
                profile_id,
                item.identity,
                item.digest,
                "provider_conflict",
                game=item.game,
                observation=item.raw,
                note=item.error or f"{repo.label} changed this game ID.",
            )
            else "duplicate"
        )

    game = item.game
    if game is None:
        return None
    if not restore and repo.has_review(connection, profile_id, item.identity, item.digest):
        return "duplicate"
    candidates = repo.candidates(connection, game, item.identity)
    verified = [candidate for candidate in candidates if candidate.verified_url]
    if len(verified) == 1 and not (verified[0].blockers or verified[0].metadata_conflicts):
        repo.games.insert_source(connection, verified[0].game_id, game.primary_source)
        return "linked"
    if not candidates:
        repo.games.insert_game(connection, game)
        return "imported"

    reason: ReviewReason = "ambiguous"
    if verified and any(candidate.blockers for candidate in verified):
        reason = "identity_conflict"
    elif (verified and any(candidate.metadata_conflicts for candidate in verified)) or all(
        candidate.metadata_conflicts for candidate in candidates
    ):
        reason = "metadata_conflict"
    return (
        "review"
        if repo.add_review(
            connection,
            profile_id,
            item.identity,
            item.digest,
            reason,
            game=game,
            reopen=restore,
        )
        else "duplicate"
    )


def review_rows(
    repo: OnlineRepository,
    connection: Connection,
    offset: int,
    limit: int,
    *,
    review_id: UUID | None = None,
) -> list[Review]:
    table = repo.reviews
    query = select(table).where(table.c.resolution.is_(None))
    if review_id is not None:
        query = query.where(table.c.id == review_id)
    rows = connection.execute(
        query.order_by(table.c.created_at.desc(), table.c.id).offset(offset).limit(limit)
    ).mappings()
    output = []
    for row in rows:
        game = _saved_game(row["game"])
        raw = row["observation"]
        candidates = repo.candidates(connection, game, row["external_id"]) if game else []
        if row["reason"] == "provider_conflict":
            candidates = []
        can_keep = None
        if review_id is not None:
            external = row["external_id"]
            can_keep = (
                game is not None
                and row["reason"] != "provider_conflict"
                and repo.exact(connection, external) is None
                and repo.suppression_row(connection, external) is None
            )
        output.append(
            Review(
                id=row["id"],
                external_id=row["external_id"],
                reason=row["reason"],
                created_at=row["created_at"],
                white=game.white_name if game else None,
                black=game.black_name if game else None,
                played_on=game.played_on if game else None,
                result=game.result if game else None,
                candidates=candidates,
                note=row["details"].get("note"),
                original_pgn=(game.primary_source.original_pgn if game else _raw_pgn(raw))
                if review_id
                else None,
                provider_metadata=(game.primary_source.source_metadata if game else raw)
                if review_id
                else None,
                can_keep_separate=can_keep,
            )
        )
    return output


def _saved_game(data: object) -> Game | None:
    if data is None:
        return None
    return Game.model_validate_json(json.dumps(data))


def _raw_pgn(raw: dict[str, JsonValue] | None) -> str | None:
    value = raw.get("pgn") if raw else None
    return value if isinstance(value, str) else None


def resolve(
    repo: OnlineRepository,
    connection: Connection,
    identity: UUID,
    decision: ReviewDecision,
) -> UUID | None:
    table = repo.reviews
    row = (
        connection.execute(
            select(table).where(table.c.id == identity, table.c.resolution.is_(None))
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise Conflict("The selected review is no longer pending.")
    saved: UUID | None = None
    if decision.action == "skip":
        resolution = "skipped"
    else:
        game = _saved_game(row["game"])
        external: str = row["external_id"]
        if game is None or row["reason"] == "provider_conflict" or repo.exact(connection, external):
            raise Conflict(
                "The provider identifier already belongs to a game or the source is invalid."
            )
        if repo.suppression_row(connection, external) is not None:
            raise Conflict("Restore the suppressed game before resolving its import.")
        candidates = repo.candidates(connection, game, external)
        if decision.action == "keep_separate":
            repo.games.insert_game(connection, game)
            resolution, saved = "kept", game.id
        else:
            match = next(
                (
                    candidate
                    for candidate in candidates
                    if candidate.game_id == decision.target_game_id
                ),
                None,
            )
            if match is None or not match.can_link:
                raise Conflict("The selected target no longer has compatible identity and color.")
            repo.games.insert_source(connection, match.game_id, game.primary_source)
            resolution, saved = "linked", match.game_id
    connection.execute(table.update().where(table.c.id == identity).values(resolution=resolution))
    return saved


def pending_count(repo: OnlineRepository, connection: Connection) -> int:
    return (
        connection.scalar(
            select(func.count())
            .select_from(repo.reviews)
            .where(repo.reviews.c.resolution.is_(None))
        )
        or 0
    )
