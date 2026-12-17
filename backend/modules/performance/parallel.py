"""Low-priority replay workers for a large, revision-checked local corpus."""

import os
from pathlib import Path
from typing import Any

from backend.modules.analysis.revisions import game_revision
from backend.modules.performance.corpus import game_moves, read_selected_run, read_snapshot
from backend.modules.performance.evidence import rows
from backend.modules.performance.report import GameSample, prepare_game


def lower_priority() -> None:
    if hasattr(os, "nice"):
        try:
            os.nice(10)
        except OSError:
            pass


def prepare_batch(
    job: tuple[Path, list[dict[str, Any]], int | None, dict[str, Any]],
) -> tuple[list[GameSample], dict[str, Any]] | None:
    database, games, depth, dimensions = job
    samples = []
    tiers: dict[str, Any] = {}
    with read_snapshot(database) as db:
        for record in games:
            if selected := record["run"]:
                if record.pop("analytics_revision") != game_revision(db, record["id"]):
                    return None
                run = rows(db, "analysis_run", id=selected["id"])
                game = rows(db, "game", id=record["id"])
                record["run"] = (
                    read_selected_run(db, run[0], game[0], game_moves(db, record["id"]), depth)
                    if run and game
                    else None
                )
                if record["run"] is None:
                    record["analysis_exclusion"] = "invalid_game_history"
            samples.append(prepare_game(record, dimensions, tiers))
    return samples, tiers
