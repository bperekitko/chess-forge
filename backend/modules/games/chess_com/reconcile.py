import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue, ValidationError
from sqlalchemy import Connection, func, select

from backend.modules.games.chess_com.game import (
    InvalidGame,
    UnsupportedGame,
    eligible,
    end_time,
    external_id,
    fingerprint,
    normalize,
)
from backend.modules.games.chess_com.models import (
    Filters,
    RecordError,
    Review,
    ReviewDecision,
    ReviewReason,
    State,
    SyncOutcome,
)
from backend.modules.games.chess_com.repository import Conflict, Repository
from backend.modules.games.models import Game
from backend.modules.games.pgn import PGNError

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


def prepare(
    records: list[JsonValue],
    name: str,
    profile_id: UUID,
    month: str,
    *,
    filters: Filters,
    state: State | None = None,
    only: str | None = None,
) -> list[Observation]:
    observations = []
    for ordinal, raw in enumerate(records, 1):
        try:
            identity = external_id(raw)
        except InvalidGame as error:
            if only is None:
                observations.append(Observation(ordinal, error=str(error)))
            continue
        if only is not None and identity != only:
            continue
        assert isinstance(raw, dict)
        stamp = None
        digest = fingerprint(raw)
        try:
            stamp = end_time(raw)
            day = datetime.fromtimestamp(stamp, UTC).date()
            if only is None:
                # The archive's UTC month is the selection boundary. Cross-month mirrors
                # cannot consume the historical quota twice.
                if day.strftime("%Y/%m") != month:
                    continue
                if state is not None and state.cutoff is not None:
                    if not state.initial_complete and (stamp, identity) >= state.cutoff:
                        continue
                    if (
                        state.initial_complete
                        and state.initial_selected >= filters.count
                        and (stamp, identity) < state.cutoff
                    ):
                        # A changed observation can still contradict an existing provider ID.
                        observations.append(Observation(ordinal, identity, stamp, digest, raw=raw))
                        continue
            if not eligible(raw, filters, day):
                observations.append(Observation(ordinal, identity, stamp, digest, raw=raw))
                continue
            game = normalize(
                raw,
                name=name,
                profile_id=profile_id,
                month=month,
                identity=identity,
                digest=digest,
            )
        except UnsupportedGame as error:
            observations.append(
                Observation(
                    ordinal,
                    identity,
                    stamp,
                    digest,
                    error=str(error),
                    unsupported=True,
                    raw=raw,
                )
            )
        except (InvalidGame, PGNError, ValidationError, UnicodeError) as error:
            detail = (
                str(error)
                if isinstance(error, (PGNError, InvalidGame))
                else "Invalid game metadata."
            )
            observations.append(
                Observation(ordinal, identity, stamp, digest, error=detail, raw=raw)
            )
        else:
            observations.append(Observation(ordinal, identity, stamp, digest, game, raw=raw))
    return sorted(observations, key=lambda observation: observation.key, reverse=True)


def ingest(
    repo: Repository,
    connection: Connection,
    profile_id: UUID,
    item: Observation,
    *,
    restore: bool = False,
) -> SyncOutcome | None:
    if item.identity is None or item.digest is None:
        return None
    if not restore and repo.suppressed(connection, item.identity) is not None:
        return "suppressed"

    exact = repo.exact(connection, item.identity)
    if exact is not None:
        if restore:
            raise Conflict("This Chess.com identifier already belongs to a game.")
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
                note=item.error or "Chess.com changed this game ID.",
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


def apply_batch(
    repo: Repository,
    connection: Connection,
    generation: UUID,
    month: str,
    observations: list[Observation],
) -> bool:
    account = repo.current(connection, generation)
    state = account.state
    for item in observations:
        if item.error is not None:
            if item.unsupported:
                state.progress.unsupported += 1
            else:
                state.progress.malformed += 1
            if len(state.progress.errors) < MAX_ERRORS:
                state.progress.errors.append(
                    RecordError(
                        month=month,
                        record=item.ordinal,
                        external_id=item.identity,
                        reason=item.error,
                    )
                )
        outcome = ingest(repo, connection, account.profile_id, item)
        if outcome is not None:
            setattr(state.progress, outcome, getattr(state.progress, outcome) + 1)
        if item.game is not None and outcome in {"imported", "linked", "review"}:
            metadata = item.game.primary_source.source_metadata or {}
            warnings = metadata.get("warnings")
            if isinstance(warnings, list):
                for warning in warnings:
                    if not isinstance(warning, str):
                        continue
                    state.progress.warnings += 1
                    if len(state.progress.record_warnings) < MAX_ERRORS:
                        state.progress.record_warnings.append(
                            RecordError(
                                month=month,
                                record=item.ordinal,
                                external_id=item.identity,
                                reason=warning,
                            )
                        )
        if (
            not state.initial_complete
            and item.game is not None
            and (state.cutoff is None or item.key < state.cutoff)
        ):
            state.initial_selected += 1
            state.cutoff = item.key
            if state.initial_selected >= account.filters.count:
                break
    repo.save_state(connection, generation, state)
    return state.initial_selected >= account.filters.count and not state.initial_complete


def review_rows(
    repo: Repository,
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
    repo: Repository,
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
        if repo.suppressed(connection, external) is not None:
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
            if (
                match is None
                or match.blockers
                or any(
                    candidate.verified_url and candidate.game_id != match.game_id
                    for candidate in candidates
                )
            ):
                raise Conflict("The selected target no longer has compatible identity and color.")
            repo.games.insert_source(connection, match.game_id, game.primary_source)
            resolution, saved = "linked", match.game_id
    connection.execute(table.update().where(table.c.id == identity).values(resolution=resolution))
    return saved


def pending_count(repo: Repository, connection: Connection) -> int:
    return (
        connection.scalar(
            select(func.count())
            .select_from(repo.reviews)
            .where(repo.reviews.c.resolution.is_(None))
        )
        or 0
    )
