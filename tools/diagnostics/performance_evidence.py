"""Read-only evidence adapter for the performance validation experiment."""

import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from sqlite3 import Row, connect

import chess

from backend.modules.analysis.compatibility import comparable, expected_lines
from backend.modules.analysis.standard import clock_fields, phase
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import content_key

SCALE = 2000
STANDARD = chess.Board().fen(en_passant="fen")


def rows(connection, table, **filters):
    where = " AND ".join(f"{key} = ?" for key in filters)
    return list(
        connection.execute(
            f"SELECT * FROM {table}" + (f" WHERE {where}" if where else ""),
            tuple(filters.values()),
        )
    )


def white_expectations(position, lines, board, *, terminal=False):
    if position["eligibility"] != "eligible" or position["fen"] != board.fen(en_passant="fen"):
        return []
    if position["terminal_outcome"] is not None:
        outcome = board.outcome(claim_draw=False)
        if not terminal or outcome is None:
            return []
        label = "draw" if outcome.winner is None else ("white" if outcome.winner else "black")
        return (
            [dict(white=2000, black=0, draw=1000)[label]]
            if (
                label == position["terminal_outcome"]
                and outcome.termination.name.lower() == position["terminal_reason"]
            )
            else []
        )
    width = expected_lines(board, position["multipv"], position["root_move"])
    depth = position["attained_depth"]
    if not width or len(lines) != width or not depth or depth < (position["requested_depth"] or 0):
        return []
    roots = set()
    values = []
    for line in sorted(lines, key=lambda row: row["rank"]):
        pv = json.loads(line["pv"])
        wdl = [line[key] for key in ("wins", "draws", "losses")]
        if (
            not pv
            or line["bound"] is not None
            or line["attained_depth"] != depth
            or any(value is None or value < 0 for value in wdl)
            or sum(wdl) != 1000
            or (position["root_move"] is not None and pv[0] != position["root_move"])
        ):
            return []
        variation = board.copy(stack=False)
        try:
            for uci in pv:
                if uci == "0000":
                    return []
                variation.push_uci(uci)
        except ValueError:
            return []
        roots.add(pv[0])
        values.append(2 * wdl[0] + wdl[1])
    return values if len(roots) == width else []


def material(board, color):
    return tuple(
        tuple(len(board.pieces(kind, side)) for kind in (5, 4, 3, 2, 1))
        for side in (color, not color)
    )


def group_material(exact):
    return tuple((q, r, b + n, p > 0) for q, r, b, n, p in exact)


def profile_key(run, game):
    fields = [
        run[key]
        for key in (
            "engine_name",
            "engine_version",
            "engine_sha256",
            "methodology_version",
            "evaluation_version",
            "classification_version",
        )
    ]
    fields += [json.loads(run[key]) for key in ("configuration", "search")]
    fields += ["uci-newgame-standard-v1", game["variant"], game["initial_fen"] == STANDARD]
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))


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


def read_run(db, run, game, boards, moves, lines_by_position):
    positions = rows(db, "analysis_position", run_id=run["id"])
    by_id = {p["id"]: p for p in positions}
    values = {}
    standard = {}
    color = game["user_color"] == "white"
    search = json.loads(run["search"])
    for p in positions:
        index = p["position_index"]
        if not 0 <= index < len(boards):
            continue
        if (
            p["purpose"] == "standard"
            and p["terminal_outcome"] is None
            and (
                p["search_protocol"] != "uci-newgame-standard-v1"
                or json.loads(p["configuration"]) != json.loads(run["configuration"])
                or any(p[key] != search[key] for key in search)
                or p["root_move"] is not None
            )
        ):
            continue
        expects = white_expectations(
            p, lines_by_position[p["id"]], boards[index], terminal=p["purpose"] == "standard"
        )
        if expects:
            values[p["id"]] = [e if color else SCALE - e for e in expects]
            if p["purpose"] == "standard":
                if index in standard:
                    raise ValueError("Ambiguous standard position")
                standard[index] = p["id"]
    stored = {r["ply"]: r for r in rows(db, "analysis_move", run_id=run["id"])}
    critical = rows(db, "analysis_critical", run_id=run["id"])
    superseded = {r["supersedes_id"] for r in critical}
    active = defaultdict(list)
    for r in critical:
        if r["move_ply"] is not None and r["id"] not in superseded:
            active[r["move_ply"]].append([r["id"], r["provenance"], r["verification_status"]])
    deeper = defaultdict(dict)
    alternatives = defaultdict(list)
    for p in positions:
        if p["id"] not in values:
            continue
        ply = p["position_index"] + 1
        if p["purpose"] in ("critical_deeper_reference", "critical_deeper_played"):
            deeper[ply][p["purpose"]] = p["id"]
        if p["purpose"] == "critical_alternatives" and len(values[p["id"]]) >= 2:
            alternatives[ply].append(p["id"])

    def same_root(first, second, ply):
        if first not in values or second not in values:
            return None
        a, b = by_id[first], by_id[second]
        if (
            a["position_index"] == b["position_index"] == ply - 1
            and a["root_move"] is None
            and b["root_move"] == moves[ply - 1].uci
            and a["search_protocol"] == b["search_protocol"] == "uci-newgame-critical-v1"
            and comparable(a, b)
        ):
            return [
                values[first][0],
                values[second][0],
                first,
                second,
                lines_by_position[first][0]["mate_winner"],
                lines_by_position[second][0]["mate_winner"],
            ]
        return None

    trace = {i: [values[pid][0], pid] for i, pid in standard.items()}
    player = []
    for ply, board in enumerate(boards[:-1], 1):
        if board.turn != color:
            continue
        move = stored.get(ply)
        b, a = trace.get(ply - 1), trace.get(ply)
        loss = cp = None
        if b and a and comparable(by_id[b[1]], by_id[a[1]], allow_terminal=True):
            loss = max(0, b[0] - a[0])
            cps = [
                ls[0]["cp"] if len(ls := lines_by_position[pid]) == 1 else None for _, pid in (b, a)
            ]
            if all(score is not None for score in cps):
                cp = max(0, (cps[0] - cps[1]) * (1 if color else -1))
        chosen = None
        if alternatives[ply]:
            chosen = max(alternatives[ply], key=lambda pid: (by_id[pid]["attained_depth"], pid))
        player.append(
            {
                "ply": ply,
                "color": game["user_color"],
                "before": b,
                "after": a,
                "loss": loss,
                "cp": cp,
                "phase": phase(board),
                "material": material(board, color),
                "label": move["preliminary_classification"] if move and loss is not None else None,
                "status": move["verification_status"] if move else None,
                "verified_label": move["verified_classification"] if move else None,
                "flags": active[ply],
                "same_root": same_root(
                    move["verification_reference_id"], move["verification_id"], ply
                )
                if move
                else None,
                "deeper": same_root(
                    deeper[ply].get("critical_deeper_reference"),
                    deeper[ply].get("critical_deeper_played"),
                    ply,
                ),
                "alternatives": [
                    chosen,
                    values[chosen],
                    by_id[chosen]["requested_depth"],
                    by_id[chosen]["multipv"],
                    board.legal_moves.count(),
                ]
                if chosen
                else None,
            }
        )
    reuse = {p["id"]: json.loads(p["reuse_origin"]) for p in positions if p["reuse_origin"]}
    return {
        "id": run["id"],
        "finished": run["completed_at_ms"],
        "trace": trace,
        "moves": player,
        "reuse": {pid: origin for pid, origin in reuse.items() if origin},
        "position_inventory": [
            [p["id"], p["purpose"], p["eligibility"], p["incomplete_reason"]] for p in positions
        ],
    }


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
                    item["profiles"][key].append(read_run(db, run, game, boards, moves, lines))
            games.append(item)
        return games


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
