"""Low-priority replay workers for a large, revision-checked local corpus."""

import os
from pathlib import Path
from typing import Any

from backend.modules.analysis.revisions import game_revision
from backend.modules.performance.clock_observations import observations
from backend.modules.performance.corpus import game_moves, read_selected_run, read_snapshot
from backend.modules.performance.evidence import rows
from backend.modules.performance.report import GameSample, prepare_game
from backend.modules.weakness.engine import prepare_coaching_game


def lower_priority() -> None:
    if hasattr(os, "nice"):
        try:
            os.nice(10)
        except OSError:
            pass


def prepare_batch(
    job: tuple[Path, list[dict[str, Any]], int | None, dict[str, Any], bool],
) -> tuple[list[GameSample], dict[str, Any]] | None:
    database, games, depth, dimensions, coaching = job
    prepare = prepare_coaching_game if coaching else prepare_game
    samples = []
    tiers: dict[str, Any] = {}
    with read_snapshot(database) as db:
        for record in games:
            clock_scope = record.pop("clock_pending", False)
            selected = record["run"]
            if selected or clock_scope:
                if record.pop("analytics_revision") != game_revision(db, record["id"]):
                    return None
                game = rows(db, "game", id=record["id"])[0]
                moves = game_moves(db, record["id"])
                if clock_scope:
                    source = rows(db, "game_source", id=game["primary_source_id"])[0]
                    record["clock"] = observations(game, source, moves)
                if selected:
                    run = rows(db, "analysis_run", id=selected["id"])
                    record["run"] = (
                        read_selected_run(
                            db,
                            run[0],
                            game,
                            moves,
                            depth,
                            include_clock=clock_scope,
                            include_inventory=not coaching,
                        )
                        if run
                        else None
                    )
                    if record["run"] is None:
                        record["analysis_exclusion"] = "invalid_game_history"
            samples.append(prepare(record, dimensions, tiers))
    return samples, tiers
