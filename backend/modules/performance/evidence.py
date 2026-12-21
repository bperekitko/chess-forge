"""Shared eligibility and player-relative evidence for stored completed searches."""

import json
from collections import defaultdict
from collections.abc import Mapping
from functools import lru_cache
from sqlite3 import Connection, Row
from typing import Any

import chess

from backend.modules.analysis.compatibility import comparable, expected_lines
from backend.modules.analysis.standard import phase
from backend.modules.analysis.store import history_identity
from backend.modules.games.models import Move

SCALE = 2000
STANDARD = chess.Board().fen(en_passant="fen")


def rows(connection: Connection, table: str, **filters: object) -> list[Row]:
    where = " AND ".join(f"{key} = ?" for key in filters)
    return list(
        connection.execute(
            f"SELECT * FROM {table}" + (f" WHERE {where}" if where else ""),
            tuple(filters.values()),
        )
    )


@lru_cache(maxsize=4096)
def _parsed_uci(uci: str) -> chess.Move:
    return chess.Move.from_uci(uci)


def legal_pv(board: chess.Board, moves: tuple[str, ...], known: list[tuple[str, ...]]) -> bool:
    # Each witness was checked from this exact board (or is a checked main-line tail).
    if any(witness[: len(moves)] == moves for witness in known):
        return True
    variation = board.copy(stack=False)
    try:
        for index, uci in enumerate(moves):
            move = _parsed_uci(uci)
            if not move:
                return False
            if variation.kings & chess.BB_SQUARES[move.from_square]:
                # Retain python-chess normalization of both castling encodings.
                move = variation.parse_uci(uci)
            elif not variation.is_legal(move):
                return False
            if index < len(moves) - 1:
                variation.push(move)
    except ValueError:
        return False
    return True


def white_expectations(
    position: Row,
    lines: list[Row],
    board: chess.Board,
    *,
    terminal: bool = False,
    fen: str | None = None,
    witnesses: list[tuple[str, ...]] | None = None,
) -> list[int]:
    if position["eligibility"] != "eligible" or position["fen"] != (
        fen if fen is not None else board.fen(en_passant="fen")
    ):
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
    width = (
        1
        if position["multipv"] == 1
        else expected_lines(board, position["multipv"], position["root_move"])
    )
    depth = position["attained_depth"]
    if not width or len(lines) != width or not depth or depth < (position["requested_depth"] or 0):
        return []
    known = witnesses if witnesses is not None else []
    roots = set()
    values = []
    for rank, line in enumerate(sorted(lines, key=lambda row: row["rank"]), 1):
        pv = tuple(json.loads(line["pv"]))
        wdl = [line[key] for key in ("wins", "draws", "losses")]
        if (
            not pv
            or line["rank"] != rank
            or (line["cp"] is None) == (line["mate_winner"] is None)
            or line["bound"] is not None
            or line["attained_depth"] != depth
            or any(value is None or value < 0 for value in wdl)
            or sum(wdl) != 1000
            or (position["root_move"] is not None and pv[0] != position["root_move"])
        ):
            return []
        if not legal_pv(board, pv, known):
            return []
        known.append(pv)
        roots.add(pv[0])
        values.append(int(2 * wdl[0] + wdl[1]))
    return values if len(roots) == width else []


def material(board: chess.Board, color: bool) -> tuple[tuple[int, ...], ...]:
    return tuple(
        tuple(
            len(board.pieces(kind, side))
            for kind in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
        )
        for side in (color, not color)
    )


def profile_key(run: Row, game: Row) -> str:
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


def read_run(
    db: Connection,
    run: Row,
    game: Row,
    boards: list[chess.Board],
    moves: list[Move],
    lines_by_position: Mapping[str, list[Row]],
    *,
    diagnostic: bool = False,
    include_clock: bool = False,
    include_review: bool = False,
    include_inventory: bool = True,
    attained_depth: int | None = None,
    phases: list[str] | None = None,
) -> dict[str, Any]:
    stored = {r["ply"]: r for r in rows(db, "analysis_move", run_id=run["id"])}
    linked = {
        m[key] for m in stored.values() for key in ("verification_reference_id", "verification_id")
    }
    positions = rows(db, "analysis_position", run_id=run["id"])
    by_id = {p["id"]: p for p in positions}
    values = {}
    standard = {}
    color = game["user_color"] == "white"
    search = json.loads(run["search"])
    configuration = json.loads(run["configuration"])
    compatible_configs: dict[str, bool] = {}
    histories: dict[int, str] = {}
    fens: dict[int, str] = {}
    witnesses: dict[int, list[tuple[str, ...]]] = defaultdict(list)
    source_uci = [move.uci for move in moves]
    root_fen = boards[0].fen(en_passant="fen")
    for p in sorted(positions, key=lambda row: row["position_index"]):
        index = p["position_index"]
        review_alternatives = (include_clock or include_review) and p[
            "purpose"
        ] == "critical_alternatives"
        if not 0 <= index < len(boards) or (
            not diagnostic
            and p["purpose"] != "standard"
            and p["id"] not in linked
            and not review_alternatives
        ):
            continue
        raw_configuration = p["configuration"]
        if raw_configuration not in compatible_configs:
            compatible_configs[raw_configuration] = json.loads(raw_configuration) == configuration
        if (
            p["purpose"] == "standard"
            and p["terminal_outcome"] is None
            and (
                p["search_protocol"] != "uci-newgame-standard-v1"
                or not compatible_configs[raw_configuration]
                or (attained_depth is not None and p["attained_depth"] != attained_depth)
                or any(p[key] != search[key] for key in search)
                or p["root_move"] is not None
            )
        ):
            continue
        if not diagnostic:
            if review_alternatives and (
                not compatible_configs[raw_configuration]
                or p["search_protocol"] != "uci-newgame-critical-v1"
                or p["root_move"] is not None
            ):
                continue
            if index not in histories:
                histories[index] = history_identity(root_fen, source_uci[:index])
            if p["history_identity"] != histories[index]:
                continue
        if index not in fens:
            fens[index] = boards[index].fen(en_passant="fen")
        known = witnesses[index]
        prior_proofs = len(known)
        expects = white_expectations(
            p,
            lines_by_position.get(p["id"], []),
            boards[index],
            terminal=p["purpose"] == "standard",
            fen=fens[index],
            witnesses=known,
        )
        if index < len(source_uci):
            witnesses[index + 1].extend(
                pv[1:] for pv in known[prior_proofs:] if len(pv) > 1 and pv[0] == source_uci[index]
            )
        if expects:
            values[p["id"]] = [e if color else SCALE - e for e in expects]
            if p["purpose"] == "standard":
                if index in standard:
                    raise ValueError("Ambiguous standard position")
                standard[index] = p["id"]
    critical = rows(db, "analysis_critical", run_id=run["id"])
    superseded = {r["supersedes_id"] for r in critical}
    active: dict[int, list[list[Any]]] = defaultdict(list)
    for r in critical:
        if r["move_ply"] is not None and r["id"] not in superseded:
            active[r["move_ply"]].append([r["id"], r["provenance"], r["verification_status"]])
    deeper: dict[int, dict[str, str]] = defaultdict(dict)
    alternatives: dict[int, list[str]] = defaultdict(list)
    for p in positions:
        if not (diagnostic or include_clock or include_review) or p["id"] not in values:
            continue
        ply = p["position_index"] + 1
        if diagnostic and p["purpose"] in ("critical_deeper_reference", "critical_deeper_played"):
            deeper[ply][p["purpose"]] = p["id"]
        if p["purpose"] == "critical_alternatives" and len(values[p["id"]]) >= 2:
            alternatives[ply].append(p["id"])

    def same_root(first: str | None, second: str | None, ply: int) -> list[Any] | None:
        if first is None or second is None or first not in values or second not in values:
            return None
        a, b = by_id[first], by_id[second]
        if (
            a["position_index"] == b["position_index"] == ply - 1
            and a["root_move"] is None
            and b["root_move"] == moves[ply - 1].uci
            and a["history_identity"] == b["history_identity"]
            and a["search_protocol"] == b["search_protocol"] == "uci-newgame-critical-v1"
            and comparable(dict(a), dict(b))
        ):
            return [
                values[first][0],
                values[second][0],
                first,
                second,
                next(line["mate_winner"] for line in lines_by_position[first] if line["rank"] == 1),
                next(
                    line["mate_winner"] for line in lines_by_position[second] if line["rank"] == 1
                ),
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
        if b and a and comparable(dict(by_id[b[1]]), dict(by_id[a[1]]), allow_terminal=True):
            loss = max(0, b[0] - a[0])
            cps = [
                next(
                    (line["cp"] for line in lines_by_position.get(pid, ()) if line["rank"] == 1),
                    None,
                )
                for _, pid in (b, a)
            ]
            if cps[0] is not None and cps[1] is not None:
                cp = max(0, (cps[0] - cps[1]) * (1 if color else -1))
        choices = sorted(alternatives[ply], key=lambda pid: (by_id[pid]["attained_depth"], pid))
        chosen = choices[-1] if choices else None
        review = (
            next(
                (
                    pid
                    for pid in reversed(choices)
                    if by_id[pid]["requested_depth"] == 22
                    and by_id[pid]["multipv"] == len(values[pid]) == 3
                    and all(len(json.loads(line["pv"])) >= 2 for line in lines_by_position[pid])
                ),
                None,
            )
            if include_review
            else None
        )
        verification = (
            same_root(move["verification_reference_id"], move["verification_id"], ply)
            if move
            else None
        )
        tier = None
        if verification and not diagnostic:
            reference = by_id[verification[2]]
            tier = {
                "configuration": json.loads(reference["configuration"]),
                "protocol": reference["search_protocol"],
                **{
                    k: reference[k] for k in ("requested_depth", "time_ms", "node_limit", "multipv")
                },
                "attained_depth": reference["attained_depth"]
                if reference["requested_depth"] is None
                else None,
            }
        player.append(
            {
                "ply": ply,
                "color": game["user_color"],
                "before": b,
                "after": a,
                "loss": loss,
                "cp": cp,
                "phase": phases[ply - 1] if phases is not None else phase(board),
                "material": (
                    material(board, color)
                    if diagnostic or (phases is not None and phases[ply - 1] == "endgame")
                    else None
                ),
                "label": move["preliminary_classification"] if move and loss is not None else None,
                "status": move["verification_status"] if move else None,
                "verified_label": move["verified_classification"] if move else None,
                "flags": active[ply],
                "same_root": verification,
                **(
                    {
                        "verification_tier": tier,
                        "verification_reason": move["unresolved_reason"] if move else None,
                        "verification_attempt_evidence": bool(
                            move and (move["verification_reference_id"] or move["verification_id"])
                        ),
                    }
                    if not diagnostic
                    else {}
                ),
                "clock_alternative_tier": (
                    {
                        "requested_depth": by_id[chosen]["requested_depth"],
                        "time_ms": by_id[chosen]["time_ms"],
                        "node_limit": by_id[chosen]["node_limit"],
                        "requested_lines": by_id[chosen]["multipv"],
                        "validated_lines": len(values[chosen]),
                        "full_root": board.legal_moves.count() == len(values[chosen]),
                        "protocol": by_id[chosen]["search_protocol"],
                        "attained_depth": by_id[chosen]["attained_depth"]
                        if by_id[chosen]["requested_depth"] is None
                        else None,
                    }
                    if chosen and include_clock
                    else None
                ),
                **(
                    {
                        "calculation_position": review,
                        "calculation_full_root": board.legal_moves.count() == len(values[review]),
                    }
                    if review
                    else {}
                ),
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
    if not include_inventory:
        return {"id": run["id"], "trace": trace, "phases": phases, "moves": player}
    reuse = {p["id"]: json.loads(p["reuse_origin"]) for p in positions if p["reuse_origin"]}
    return {
        "id": run["id"],
        "finished": run["completed_at_ms"],
        "trace": trace,
        **(
            {
                "phases": phases,
                "standard_inventory": [
                    [p["position_index"], p["id"]] for p in positions if p["purpose"] == "standard"
                ],
            }
            if not diagnostic
            else {}
        ),
        "moves": player,
        **(
            {
                "review_lines": {
                    pid: [
                        {"rank": line["rank"], "pv": json.loads(line["pv"])}
                        for line in sorted(lines_by_position[pid], key=lambda line: line["rank"])
                    ]
                    for pid in sorted(values)
                    if pid in lines_by_position
                }
            }
            if include_review
            else {}
        ),
        **(
            {
                "line_ranks": {
                    pid: sorted(line["rank"] for line in lines_by_position.get(pid, []))
                    for pid in values
                }
            }
            if not diagnostic
            else {}
        ),
        "reuse": {pid: origin for pid, origin in reuse.items() if origin},
        "position_inventory": [
            [p["id"], p["purpose"], p["eligibility"], p["incomplete_reason"]] for p in positions
        ],
    }
