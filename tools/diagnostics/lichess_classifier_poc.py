"""Offline 09.6.2b PoC. Freeze and classify private evidence in separate steps."""

import argparse
import hashlib
import json
import logging
import os
import sqlite3
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import chess
import chess.pgn

from .performance_metrics import SCALE, select_run
from .weakness_validation import mate_moves, tactical_opportunities

REVISION = "8e24b6d5e2b9618e41581a327926e4ac67c610a2"
QUOTAS = {
    "mate_played": 10,
    "mate_missed": 10,
    "mate_allowed": 8,
    "mate_prevented": 12,
    "significant_loss": 30,
    "quiet_opening_control": 30,
}
CONTEXT = {
    "advantage",
    "crushing",
    "equality",
    "oneMove",
    "short",
    "long",
    "veryLong",
    "pawnEndgame",
    "queenEndgame",
    "rookEndgame",
    "bishopEndgame",
    "knightEndgame",
    "queenRookEndgame",
    "defensiveMove",
    "quietMove",
    "castling",
    "advancedPawn",
    "kingsideAttack",
    "queensideAttack",
}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(data, output, sort_keys=True, indent=2)
        output.write("\n")


def stored_lines(db, run, index, fen):
    lines = []
    for row in db.execute(
        """SELECT p.id, p.fen, p.purpose, p.root_move, p.multipv, p.attained_depth,
                  l.rank, l.pv, l.cp, l.mate
           FROM analysis_position p JOIN analysis_line l ON l.position_id = p.id
           WHERE p.run_id = ? AND p.position_index = ? AND p.eligibility = 'eligible'
             AND l.bound IS NULL
           ORDER BY p.purpose, p.id, l.rank""",
        (run, index),
    ):
        item = dict(row)
        assert chess.Board(item.pop("fen")).fen() == fen
        item["pv"] = json.loads(item["pv"])
        lines.append(item)
    return lines


def freeze(snapshot, performance, output):
    source_hash = digest(snapshot)
    manifest = json.loads(performance.read_text())
    assert manifest["snapshot_sha256"] == source_hash
    profile = manifest["profiles"][0]
    population = set(manifest["development"]) | set(manifest["holdout"])
    candidates = defaultdict(list)

    with closing(
        sqlite3.connect(f"{snapshot.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        for game in manifest["games"]:
            game_id = game["id"]
            if game_id not in population:
                continue
            run = select_run(game["profiles"].get(profile, ()))
            if run is None:
                continue
            own = {m["ply"]: m for m in run["moves"]}
            initial = db.execute("SELECT initial_fen FROM game WHERE id=?", (game_id,)).fetchone()[
                0
            ]
            board = chess.Board(initial)
            before_previous = None
            previous = None
            for record in db.execute(
                "SELECT ply, uci FROM game_move WHERE game_id=? ORDER BY ply", (game_id,)
            ):
                ply, uci = record
                played = board.parse_uci(uci)
                evidence = own.get(ply)
                if evidence and evidence["loss"] is not None and previous:
                    tactics = tactical_opportunities(board, played)
                    if "missed_mate_in_one" in tactics:
                        group = "mate_missed" if tactics["missed_mate_in_one"] else "mate_played"
                    elif "allowed_mate_in_one" in tactics:
                        group = (
                            "mate_allowed" if tactics["allowed_mate_in_one"] else "mate_prevented"
                        )
                    elif evidence["loss"] >= SCALE / 10:
                        group = "significant_loss"
                    elif (
                        3 <= ply <= 10
                        and evidence["loss"] <= SCALE / 100
                        and not (
                            board.is_check()
                            or board.is_capture(played)
                            or board.gives_check(played)
                        )
                    ):
                        group = "quiet_opening_control"
                    else:
                        group = None
                    if group:
                        candidates[group].append(
                            {
                                "game": game_id,
                                "run": run["id"],
                                "ply": ply,
                                "played": uci,
                                "previous": previous,
                                "setup_fen": before_previous,
                                "fen": board.fen(),
                                "after_fen": after_move(board, played).fen(),
                                "group": group,
                                "loss": evidence["loss"],
                                "before_id": evidence["before"][1],
                                "after_id": evidence["after"][1],
                            }
                        )
                before_previous, previous = board.fen(), uci
                board.push(played)

        sample = []
        seen = set()
        for group, quota in QUOTAS.items():
            ordered = sorted(
                candidates[group],
                key=lambda row: hashlib.sha256(
                    f"09.6.2b/{row['game']}/{row['ply']}".encode()
                ).hexdigest(),
            )
            chosen = []
            for row in ordered:
                key = chess.Board(row["fen"]).epd()
                if key in seen:
                    continue
                chosen.append(row)
                seen.add(key)
                if len(chosen) == quota:
                    break
            if len(chosen) != quota:
                raise ValueError(f"{group}: only {len(chosen)} distinct positions")
            for row in chosen:
                row["sample_id"] = f"P{len(sample) + 1:03}"
                row["before"] = stored_lines(db, row["run"], row["ply"] - 1, row["fen"])
                row["after"] = stored_lines(db, row["run"], row["ply"], row["after_fen"])
                sample.append(row)

    write(
        output,
        {
            "snapshot_sha256": source_hash,
            "performance_sha256": digest(performance),
            "candidates": {k: len(v) for k, v in candidates.items()},
            "positions": sample,
        },
    )


def after_move(board, move):
    result = board.copy(stack=False)
    result.push(move)
    return result


def line_for(lines, position_id):
    return next((line for line in lines if line["id"] == position_id and line["rank"] == 1), None)


def tag(row, line, after, puzzle_type, cook):
    if not line or not line["pv"]:
        return {"unsupported": "no_stored_pv"}
    setup = row["fen"] if after else row["setup_fen"]
    trigger = row["played"] if after else row["previous"]
    board = chess.Board(setup)
    game = chess.pgn.Game()
    game.setup(board)
    node = game
    sans = []
    for uci in [trigger, *line["pv"]]:
        move = board.parse_uci(uci)
        sans.append(board.san(move))
        board.push(move)
        node = node.add_main_variation(move)
    solver = chess.Board(row["after_fen"] if after else row["fen"]).turn
    if board.is_checkmate() and board.turn == solver:
        return {"unsupported": "pv_ends_in_solver_defeat"}
    if line["cp"] is None and not board.is_checkmate():
        return {"unsupported": "mate_score_without_mate_endpoint"}
    # cook ignores cp on a mating line. The adapter supplies a required placeholder there.
    cp = 0 if board.is_checkmate() else line["cp"] * (1 if solver else -1)
    tags = sorted(cook(puzzle_type(row["sample_id"], game, cp)))
    return {
        "tags": tags,
        "motif_tags": sorted(set(tags) - CONTEXT),
        "pv_san": sans[1:],
        "line": line["id"],
    }


def classify(upstream, sample_path, output):
    revision = subprocess.check_output(
        ["git", "-C", upstream, "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != REVISION or subprocess.check_output(
        ["git", "-C", upstream, "status", "--porcelain", "--untracked-files=no"]
    ):
        raise ValueError("Expected the clean pinned upstream checkout")
    sys.path.insert(0, str(upstream.resolve() / "tagger"))
    from cook import cook
    from model import Puzzle

    logging.getLogger("cook").setLevel(logging.WARNING)
    sample = json.loads(sample_path.read_text())
    jobs = []
    for row in sample["positions"]:
        best = line_for(row["before"], row["before_id"])
        reply = line_for(row["after"], row["after_id"])
        jobs.append((row, best, reply))

    elapsed = []
    for _ in range(7):
        start = time.perf_counter()
        predictions = [
            {
                "id": row["sample_id"],
                "best": tag(row, best, False, Puzzle, cook),
                "reply": tag(row, reply, True, Puzzle, cook),
            }
            for row, best, reply in jobs
        ]
        elapsed.append(time.perf_counter() - start)

    for (row, best, _), prediction in zip(jobs, predictions, strict=True):
        board = chess.Board(row["fen"])
        played = board.parse_uci(row["played"])
        after = after_move(board, played)
        prediction["group"] = row["group"]
        prediction["played_best_root"] = bool(
            best and best["pv"] and best["pv"][0] == row["played"]
        )
        prediction["reference"] = {
            "best_mate_in_one": [move.uci() for move in mate_moves(board)],
            "reply_mate_in_one": [move.uci() for move in mate_moves(after)],
        }
    write(
        output,
        {
            "revision": revision,
            "sample_sha256": digest(sample_path),
            "median_seconds": statistics.median(elapsed),
            "seconds": elapsed,
            "results": predictions,
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, filenames in (
        ("freeze", ("snapshot", "performance", "output")),
        ("classify", ("upstream", "sample", "output")),
    ):
        command = commands.add_parser(name)
        for filename in filenames:
            command.add_argument(filename, type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        freeze(args.snapshot, args.performance, args.output)
    else:
        classify(args.upstream, args.sample, args.output)


if __name__ == "__main__":
    main()
