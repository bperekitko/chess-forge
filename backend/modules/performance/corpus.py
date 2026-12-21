"""Read a consistent local Performance corpus without queuing engine work."""

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path
from sqlite3 import Connection, Row, connect
from typing import Annotated, Any, Literal, Self
from uuid import UUID

import chess
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.modules.analysis.revisions import AnalyticsStamp, game_revision
from backend.modules.analysis.standard import phase
from backend.modules.games.models import Color, Move, Provider
from backend.modules.games.store import content_key
from backend.modules.performance.clock_observations import archive_scope, observations
from backend.modules.performance.evidence import STANDARD, profile_key, read_run, rows

Key = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class PerformanceFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    player_id: UUID | None = None
    provider: Provider | None = None
    color: Color | None = None
    rated: bool | None = None
    time_control: Annotated[str, Field(max_length=100)] | None = None
    since: date | None = None
    until: date | None = None
    compare: bool = False
    dashboard: bool = False
    cohort: Key | None = None
    analysis_profile: Key | None = None
    evidence_game: UUID | None = None
    attained_depth: Annotated[int, Field(ge=1, le=2**31 - 1)] | None = None

    @model_validator(mode="after")
    def check_period(self) -> Self:
        if self.since and self.until and self.since >= self.until:
            raise ValueError("The half-open period requires since < until.")
        if self.compare and (self.since is None or self.until is None):
            raise ValueError("Comparison requires both since and until.")
        if self.compare and self.prior_since is None:
            raise ValueError("The prior period is outside the supported date range.")
        return self

    @property
    def prior_since(self) -> date | None:
        if self.compare and self.since is not None and self.until is not None:
            duration = self.until - self.since
            if duration >= self.since - date.min + timedelta(days=1):
                raise ValueError("The prior period is outside the supported date range.")
            return self.since - duration
        return None


def identifier(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def start_type(initial_fen: str | None) -> str | None:
    return ("standard" if initial_fen == STANDARD else "setup") if initial_fen else None


def source_metadata(game: Row, source: Row) -> dict[str, Any]:
    provider = source["provider"]
    metadata = json.loads(source["source_metadata"] or "{}") or {}
    raw = metadata.get("provider") or {}
    color = game["user_color"]
    fen_fields = (game["initial_fen"] or "").split()
    starting_color = (
        {"w": "white", "b": "black"}.get(fen_fields[1]) if len(fen_fields) == 6 else None
    )
    own_moves = (
        (game["plies"] + int(color == starting_color)) // 2 if starting_color and color else None
    )
    ratings = []
    for side in ("white", "black"):
        observation = (
            raw.get(side) if provider == "chess_com" else (raw.get("players") or {}).get(side)
        )
        rating = game[f"{side}_rating"]
        ratings.append(
            rating
            if isinstance(observation, dict) and observation.get("rating") == rating
            else None
        )
    return {
        "id": game["id"],
        "fingerprint": game["content_key"],
        "white_name": game["white_name"],
        "black_name": game["black_name"],
        "source_decisions": own_moves,
        "plies": game["plies"],
        "start_type": start_type(game["initial_fen"]),
        "source": source["id"],
        "recorded_id": source["external_id"],
        "color": color,
        "date": game["played_on"],
        "start": game["started_at_ms"],
        "end": game["ended_at_ms"],
        "provider_status": raw.get("status"),
        "provider_winner": raw.get("winner"),
        "provider": provider,
        "provider_results": (
            {side: (raw.get(side) or {}).get("result") for side in ("white", "black")}
            if provider == "chess_com"
            else {}
        ),
        "result": game["result"],
        "termination": game["termination"],
        "ratings": ratings,
    }


def cohort_dimensions(game: Row) -> dict[str, Any]:
    provider = game["provider"]
    control = game["time_control"]
    return {
        "player_id": game["profile_id"],
        "setting": "online" if provider in ("chess_com", "lichess") else "unknown",
        "provider": provider,
        "category": game["time_class"],
        "control": control,
        "base_ms": game["initial_clock_ms"],
        "increment_ms": (
            0
            if provider == "chess_com"
            and control
            and control.isdecimal()
            and game["increment_ms"] is None
            else game["increment_ms"]
        ),
        "rated": None if game["rated"] is None else bool(game["rated"]),
        "variant": game["variant"],
        "start_type": start_type(game["initial_fen"]),
    }


def window_label(game: Row, filters: PerformanceFilters) -> Literal["current", "prior"] | None:
    when = game["played_on"]
    if when is None:
        return None if filters.since or filters.until else "current"
    if filters.until and when >= filters.until.isoformat():
        return None
    if filters.since and when < filters.since.isoformat():
        prior = filters.prior_since
        return "prior" if prior and when >= prior.isoformat() else None
    return "current"


@contextmanager
def read_snapshot(database: Path) -> Iterator[Connection]:
    with closing(connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db


def game_moves(db: Connection, game_id: str) -> list[Move]:
    return [
        Move.model_construct(**dict(r))
        for r in db.execute("SELECT * FROM game_move WHERE game_id = ? ORDER BY ply", (game_id,))
    ]


def candidate_games(
    db: Connection, filters: PerformanceFilters, *, revision_only: bool = False
) -> Iterator[Row]:
    projection = (
        "coalesce(ar.revision, 0) AS analytics_revision"
        if revision_only
        else "(SELECT COUNT(*) FROM game_move m WHERE m.game_id=g.id) AS plies"
    )
    join = "LEFT JOIN analytics_revision ar ON ar.game_id=g.id" if revision_only else ""
    return db.execute(
        f"""SELECT g.*, s.provider, {projection}
           FROM game g JOIN game_source s ON s.id=g.primary_source_id
           {join}
           WHERE (:player IS NULL OR g.profile_id=:player)
             AND (:provider IS NULL OR s.provider=:provider)
             AND (:color IS NULL OR g.user_color=:color)
             AND (:rated IS NULL OR g.rated=:rated)
             AND (:control IS NULL OR g.time_control=:control)
           ORDER BY g.id""",
        {
            "player": filters.player_id.hex if filters.player_id else None,
            "provider": filters.provider,
            "color": filters.color,
            "rated": filters.rated,
            "control": filters.time_control,
        },
    )


def classify_game(
    game: Row, filters: PerformanceFilters
) -> tuple[dict[str, Any], str, Literal["current", "prior"] | None, str | None]:
    dimensions = cohort_dimensions(game)
    cohort = identifier(dimensions)
    if filters.cohort is not None and filters.cohort != cohort:
        return dimensions, cohort, None, "outside_cohort"
    if not game["included_in_diagnostics"]:
        return dimensions, cohort, None, "diagnostic_exclusion"
    window = window_label(game, filters)
    reason = None if window else "undated" if game["played_on"] is None else "outside_period"
    return dimensions, cohort, window, reason


def performance_scope(db: Connection, filters: PerformanceFilters) -> str:
    selection = []
    coverage: dict[str, int] = defaultdict(int)
    for game in candidate_games(db, filters, revision_only=True):
        _, cohort, window, reason = classify_game(game, filters)
        if window is not None:
            selection.append((game["id"], cohort, window, game["analytics_revision"]))
        elif reason is not None and reason != "outside_cohort":
            coverage[reason] += 1
    return identifier((selection, coverage))


def read_corpus(
    database: Path,
    filters: PerformanceFilters,
    *,
    prepare: Callable[[dict[str, Any], dict[str, Any]], Any] | None = None,
    defer_replay_at: int | None = None,
    include_observation_inputs: bool = False,
    include_inventory: bool = True,
    capture: Callable[[Connection], AnalyticsStamp] | None = None,
) -> dict[str, Any]:
    groups: dict[str, Any] = {}
    selected: list[tuple[Row, Literal["current", "prior"], dict[str, Row], bool]] = []
    coverage: dict[str, int] = defaultdict(int)
    with read_snapshot(database) as db:
        stamp = capture(db) if capture else None
        for game in candidate_games(db, filters):
            dimensions, cohort, window, reason = classify_game(game, filters)
            if window is None:
                if reason is not None and reason != "outside_cohort":
                    coverage[reason] += 1
                continue
            group = groups.setdefault(
                cohort, {"id": cohort, "dimensions": dimensions, "population": 0, "profiles": {}}
            )
            group["population"] += 1
            by_profile: dict[str, Row] = {}
            has_completed = False
            for run in rows(db, "analysis_run", game_id=game["id"]):
                if run["status"] != "completed" or run["completed_at_ms"] is None:
                    continue
                has_completed = True
                if (
                    not game["initial_fen"]
                    or not game["user_color"]
                    or not game["content_key"]
                    or run["game_fingerprint"] != game["content_key"]
                ):
                    continue
                identity = json.loads(profile_key(run, game))
                key = identifier(identity)
                incumbent = by_profile.get(key)
                if incumbent is None or (run["completed_at_ms"], run["id"]) > (
                    incumbent["completed_at_ms"],
                    incumbent["id"],
                ):
                    by_profile[key] = run
                group["profiles"].setdefault(key, {"identity": identity, "games": 0})
            for key in by_profile:
                group["profiles"][key]["games"] += 1
            selected.append((game, window, by_profile, has_completed))

        if not groups or (len(groups) != 1 and not filters.dashboard):
            return {
                "stamp": stamp,
                "cohorts": groups,
                "coverage": dict(coverage),
                "games": [],
                "selected_profile": None,
                "depth_status": None,
            }
        group = min(
            groups.values(),
            key=lambda group: (
                -max(
                    (
                        profile["games"]
                        for key, profile in group["profiles"].items()
                        if filters.analysis_profile is None or key == filters.analysis_profile
                    ),
                    default=0,
                ),
                -group["population"],
                group["id"],
            ),
        )
        source_games = []
        available = group["profiles"]
        profile = filters.analysis_profile or (
            next(iter(available)) if len(available) == 1 else None
        )
        if filters.dashboard and profile is None and available:
            profile = min(available, key=lambda key: (-available[key]["games"], key))
        data = []
        time_only = bool(
            profile in available and available[profile]["identity"][7]["requested_depth"] is None
        )
        depths: Counter[int] = Counter()
        if time_only:
            for game, _, profiles, _ in selected:
                if profile not in profiles or identifier(cohort_dimensions(game)) != group["id"]:
                    continue
                depths.update(
                    row[0]
                    for row in db.execute(
                        """SELECT DISTINCT attained_depth FROM analysis_position
                           WHERE run_id = ? AND purpose = 'standard' AND eligibility = 'eligible'
                                 AND terminal_outcome IS NULL AND attained_depth IS NOT NULL""",
                        (profiles[profile]["id"],),
                    )
                )
            available[profile]["attained_depths"] = sorted(depths)
        depth = filters.attained_depth if time_only else None
        if filters.dashboard and depth is None and depths:
            depth = min(depths, key=lambda d: (-depths[d], -d))
        invalid_depth = filters.attained_depth is not None and (
            not time_only or depth not in depths
        )
        deferred = (
            not include_observation_inputs
            and defer_replay_at is not None
            and available.get(profile, {}).get("games", 0) >= defer_replay_at
            and not invalid_depth
            and not (time_only and depth is None)
        )
        for game, window, profiles, has_completed in selected:
            source = rows(db, "game_source", id=game["primary_source_id"])[0]
            record = source_metadata(game, source)
            if filters.dashboard:
                cohort = identifier(cohort_dimensions(game))
                source_games.append({**record, "cohort": cohort, "window": window})
                if cohort != group["id"]:
                    continue
            # Finish source replay in the worker when engine replay is also deferred.
            clock_scope = archive_scope(game, source)
            moves = None
            if include_observation_inputs or (clock_scope and not deferred):
                moves = game_moves(db, game["id"])
            if include_observation_inputs and moves is not None:
                record["initial_fen"] = game["initial_fen"]
                record["analytics_revision"] = game_revision(db, game["id"])
                record["source_moves"] = [(move.ply, move.uci) for move in moves]
                record["replay_fingerprint_valid"] = (
                    content_key(game["initial_fen"], moves) == game["content_key"]
                )
            if clock_scope and moves is not None:
                record["clock"] = observations(game, source, moves)
            selected_run = profiles.get(profile) if profile is not None else None
            if deferred and (clock_scope or selected_run is not None):
                record["clock_pending"] = clock_scope
                record["analytics_revision"] = game_revision(db, game["id"])
            evidence = None
            reason = None
            if selected_run is None:
                reason = (
                    "profile_required"
                    if profile is None and available
                    else "incompatible_completed_run"
                    if has_completed
                    else "no_completed_run"
                )
            elif invalid_depth:
                reason = "unavailable_depth"
            elif time_only and depth is None:
                reason = "attained_depth_required"
            elif deferred:
                evidence = {"id": selected_run["id"]}
            else:
                evidence = read_selected_run(
                    db,
                    selected_run,
                    game,
                    moves if moves is not None else game_moves(db, game["id"]),
                    depth,
                    include_clock=clock_scope,
                    include_review=include_observation_inputs,
                    include_inventory=include_inventory,
                )
                if evidence is None:
                    reason = "invalid_game_history"
            record.update(window=window, run=evidence, analysis_exclusion=reason)
            data.append(
                prepare(record, group["dimensions"]) if prepare and not deferred else record
            )
    return {
        "stamp": stamp,
        "cohorts": groups,
        "coverage": dict(coverage),
        "games": data,
        "deferred_replay": deferred,
        "source_games": source_games,
        "selected_cohort": group["id"],
        "selected_depth": depth,
        "selected_profile": profile,
        "depth_status": (
            "unavailable_depth"
            if invalid_depth
            else "select_depth"
            if time_only and depth is None
            else None
        ),
    }


def read_selected_run(
    db: Connection,
    run: Row,
    game: Row,
    moves: list[Move],
    attained_depth: int | None,
    *,
    include_clock: bool = False,
    include_review: bool = False,
    include_inventory: bool = True,
) -> dict[str, Any] | None:
    if content_key(game["initial_fen"], moves) != run["game_fingerprint"]:
        return None
    terminal_indexes = {
        row[0]
        for row in db.execute(
            """SELECT position_index FROM analysis_position
               WHERE run_id = ? AND purpose = 'standard' AND terminal_outcome IS NOT NULL""",
            (run["id"],),
        )
    }
    try:
        board = chess.Board(game["initial_fen"])
        if not board.is_valid():
            return None
        boards = [board.copy()]
        phases: list[str] = [phase(board)]
        has_promotion = False
        for index, move in enumerate(moves, 1):
            if index != move.ply or move.uci == "0000":
                return None
            played = board.push_uci(move.uci)
            has_promotion |= played.promotion is not None
            phases.append(phase(board, has_promotion=has_promotion))
            boards.append(board.copy(stack=index in terminal_indexes))
    except ValueError:
        return None
    lines: dict[str, list[Row]] = defaultdict(list)
    for line in db.execute(
        """SELECT l.* FROM analysis_position p JOIN analysis_line l ON l.position_id = p.id
           WHERE p.run_id = ? ORDER BY p.position_index, l.rank""",
        (run["id"],),
    ):
        lines[line["position_id"]].append(line)
    return {
        **read_run(
            db,
            run,
            game,
            boards,
            moves,
            lines,
            attained_depth=attained_depth,
            phases=phases,
            include_clock=include_clock,
            include_review=include_review,
            include_inventory=include_inventory,
        ),
        "plies": len(moves),
    }


def read_game_evidence(
    database: Path, game_id: str, run_id: str | None, attained_depth: int | None
) -> dict[str, Any] | None:
    with read_snapshot(database) as db:
        game = db.execute(
            """SELECT g.*, (SELECT count(*) FROM game_move m WHERE m.game_id=g.id) AS plies
               FROM game g WHERE id=? AND included_in_diagnostics""",
            (game_id,),
        ).fetchone()
        if game is None:
            return None
        source = rows(db, "game_source", id=game["primary_source_id"])[0]
        record = source_metadata(game, source)
        clock_scope = archive_scope(game, source)
        moves = game_moves(db, game_id) if clock_scope or run_id is not None else []
        if clock_scope:
            record["clock"] = observations(game, source, moves)
        evidence = None
        if run_id is not None:
            run = db.execute(
                """SELECT * FROM analysis_run WHERE id=? AND game_id=? AND status='completed'""",
                (run_id, game_id),
            ).fetchone()
            if run is None:
                return None
            evidence = read_selected_run(
                db, run, game, moves, attained_depth, include_clock=clock_scope
            )
            if evidence is None:
                return None
        notation = {}
        if moves:
            start = chess.Board(game["initial_fen"])
            for move in moves:
                offset = move.ply - 1 + int(not start.turn)
                dots = "..." if offset % 2 else "."
                notation[move.ply] = f"{start.fullmove_number + offset // 2}{dots}{move.san}"
        return {**record, "run": evidence, "notation": notation}


def has_rated_pool(dimensions: Mapping[str, Any]) -> bool:
    return (
        dimensions["rated"] is True
        and dimensions["setting"] == "online"
        and dimensions["category"] is not None
    )
