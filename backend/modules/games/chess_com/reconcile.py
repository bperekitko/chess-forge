from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue, ValidationError
from sqlalchemy import Connection

from backend.modules.games.chess_com.game import (
    InvalidGame,
    UnsupportedGame,
    eligible,
    end_time,
    external_id,
    fingerprint,
    normalize,
)
from backend.modules.games.chess_com.models import Filters, RecordError, State
from backend.modules.games.chess_com.repository import Repository
from backend.modules.games.online_reconcile import MAX_ERRORS, Observation, ingest
from backend.modules.games.pgn import PGNError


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
