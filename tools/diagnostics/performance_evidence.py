"""Read-only evidence adapter for the performance validation experiment."""

import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from sqlite3 import Row, connect

import chess

from backend.modules.analysis.standard import clock_fields
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import content_key
from backend.modules.performance.evidence import SCALE as SCALE
from backend.modules.performance.evidence import STANDARD as STANDARD
from backend.modules.performance.evidence import profile_key, read_run, rows
from backend.modules.performance.evidence import white_expectations as white_expectations


def group_material(exact):
    return tuple((q, r, b + n, p > 0) for q, r, b, n, p in exact)


def primary_profile(key):
    *_, config, search, _, variant, standard = json.loads(key)
    return (
        variant == "standard"
        and standard
        and config["threads"] == 3
        and config["hash_mib"] == 128
        and search["requested_depth"] == 18
        and search["multipv"] == 1
    )


def source_record(game, sources, moves, boards):
    source = next(s for s in sources if s["id"] == game["primary_source_id"])
    metadata = json.loads(source["source_metadata"] or "{}") or {}
    raw = metadata.get("provider") or {}
    color = game["user_color"]
    clocks = []
    model = Game.model_construct(
        moves=moves,
        primary_source=GameSource.model_construct(
            provider=source["provider"],
            id=source["id"],
            source_metadata=metadata,
        ),
        initial_clock_ms=game["initial_clock_ms"],
        increment_ms=game["increment_ms"],
        time_control=game["time_control"],
    )
    for ply, board in enumerate(boards[:-1], 1):
        if color == ("white" if board.turn else "black"):
            fields = clock_fields(model, ply)
            clocks.append({"ply": ply, **fields})
    ratings = []
    for side in ("white", "black"):
        observation = (
            raw.get(side)
            if source["provider"] == "chess_com"
            else ((raw.get("players") or {}).get(side))
        )
        ratings.append(observation.get("rating") if isinstance(observation, dict) else None)
    return {
        "id": game["id"],
        "profile": game["profile_id"],
        "color": color,
        "date": game["played_on"],
        "start": game["started_at_ms"],
        "end": game["ended_at_ms"],
        "included": bool(game["included_in_diagnostics"]),
        "provider": source["provider"],
        "source": source["id"],
        "source_count": len(sources),
        "rated": game["rated"],
        "variant": game["variant"],
        "standard": game["initial_fen"] == STANDARD,
        "control": game["time_control"],
        "category": game["time_class"],
        "setting": "online" if source["provider"] in ("chess_com", "lichess") else "unknown",
        "result": game["result"],
        "termination": game["termination"],
        "ratings": [game["white_rating"], game["black_rating"]],
        "raw_ratings": ratings,
        "rating_header_match": [
            (metadata.get("tags") or {}).get(f"{side.title()}Elo") == str(game[f"{side}_rating"])
            for side in ("white", "black")
        ],
        "provider_status": raw.get("status"),
        "raw_pgn_clock_tags": (source["original_pgn"] or "").count("[%clk "),
        "clock_samples": sum(m.clock_remaining_ms is not None for m in moves),
        "raw_clock_metadata": [
            bool(raw.get("clocks")),
            bool(raw.get("clock")),
            bool(raw.get("swissTour")),
        ],
        "allocation": game["initial_clock_ms"],
        "increment": game["increment_ms"],
        "clocks": clocks,
        "plies": len(moves),
        "fingerprint": content_key(game["initial_fen"], moves),
    }


def extract(path: Path):
    with closing(connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        lines = defaultdict(list)
        for line in rows(db, "analysis_line"):
            lines[line["position_id"]].append(line)
        games = []
        for game in sorted(rows(db, "game"), key=lambda row: row["id"]):
            sources = rows(db, "game_source", game_id=game["id"])
            moves = [
                Move.model_construct(**dict(r))
                for r in sorted(rows(db, "game_move", game_id=game["id"]), key=lambda r: r["ply"])
            ]
            board = chess.Board(game["initial_fen"])
            boards = [board.copy()]
            for move in moves:
                if move.uci == "0000":
                    raise ValueError("Source contains a null move")
                board.push_uci(move.uci)
                boards.append(board.copy())
            item = source_record(game, sources, moves, boards)
            item["run_inventory"] = Counter()
            item["profiles"] = defaultdict(list)
            for run in rows(db, "analysis_run", game_id=game["id"]):
                item["run_inventory"][run["status"]] += 1
                if (
                    run["status"] == "completed"
                    and run["completed_at_ms"] is not None
                    and run["game_fingerprint"] == item["fingerprint"]
                    and item["color"]
                ):
                    key = profile_key(run, game)
                    item["profiles"][key].append(
                        read_run(db, run, game, boards, moves, lines, diagnostic=True)
                    )
            games.append(item)
        return games


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
