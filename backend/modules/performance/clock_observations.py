"""Source-only observations for the validated rated Chess.com Rapid archive."""

import json
from dataclasses import asdict
from sqlite3 import Row
from typing import Any

import chess

from backend.modules.analysis.standard import phase
from backend.modules.games.models import Move
from backend.modules.performance.archive_clock import (
    REVIEW,
    Clock,
    control_pair,
    debit,
    eligibility,
    ending,
    read_pgn,
)


def bands(start: tuple[int, int], bounds: tuple[int, int]) -> tuple[str, str]:
    lo, hi = start
    lower, upper = bounds
    pressure = "pressure" if hi <= 30_000 else "normal" if lo > 30_000 else "ambiguous"
    if lo > 0:
        if upper * 50 <= lo:
            return pressure, "rapid"
        if lower * 5 >= hi:
            return pressure, "prolonged"
        if lower * 50 > hi and upper * 5 < lo:
            return pressure, "intermediate"
    return pressure, "ambiguous"


def archive_scope(game: Row, source: Row) -> bool:
    return (
        source["provider"] == "chess_com"
        and game["time_class"] == "rapid"
        and game["rated"] == 1
        and game["variant"] == "standard"
        and game["initial_fen"] == chess.STARTING_FEN
        and game["user_color"] in ("white", "black")
        and control_pair(game["time_control"]) == (600_000, 0)
    )


def observations(game: Row, source: Row, moves: list[Move]) -> dict[str, Any]:
    raw = (json.loads(source["source_metadata"] or "{}") or {}).get("provider") or {}
    pgn = source["original_pgn"]
    headers: dict[str, str] = {}
    fen = ""
    mainline: list[tuple[bool, int, str, Clock]] = []
    phases: list[str] = []
    if pgn:
        try:
            headers, fen, mainline = read_pgn(
                pgn,
                visit_before=lambda board, promoted: phases.append(
                    phase(board, has_promotion=promoted)
                ),
            )
        except ValueError:
            pass
    outcomes = {side: (raw.get(side) or {}).get("result") for side in ("white", "black")}
    reason = ending(outcomes, game["result"])
    aligned = bool(fen) and [(m.ply, m.uci) for m in moves] == [
        (i, m[2]) for i, m in enumerate(mainline, 1)
    ]
    issue = None
    if not pgn or raw.get("pgn") != pgn:
        issue = "missing_or_conflicting_pgn"
    elif not aligned:
        issue = "mainline_mismatch"
    elif (
        fen != chess.STARTING_FEN
        or raw.get("rules") != "chess"
        or headers.get("Variant", "Standard").lower() not in ("standard", "chess", "normal")
    ):
        issue = "unsupported_start_or_rules"
    elif raw.get("time_class") != "rapid" or raw.get("rated") is not True:
        issue = "conflicting_archive_category"
    elif any(
        control_pair(value) != (600_000, 0)
        for value in (raw.get("time_control"), headers.get("TimeControl"), game["time_control"])
    ):
        issue = "unsupported_or_conflicting_control"
    elif game["initial_clock_ms"] != 600_000 or game["increment_ms"] not in (0, None):
        issue = "conflicting_canonical_credit"
    elif reason == "unknown" or headers.get("Result") != game["result"]:
        issue = "unsupported_or_conflicting_result"

    records = []
    for index, move in enumerate(moves):
        if index % 2 == int(game["user_color"] == "black"):
            current = mainline[index][3] if index < len(mainline) else Clock(None, None, "missing")
            prev = mainline[index - 2][3] if 2 <= index < len(mainline) else None
            previous_move = moves[index - 2] if index >= 2 else None
            flags = [issue] if issue else []
            if reason == "abandonment":
                flags.append("abandonment_game")
            if index < 2:
                flags.append("first_for_side")
            if index == len(moves) - 1:
                flags.append("final_recorded_ply")
            if reason in REVIEW and index >= len(moves) - 2:
                flags.append("timeout_last_for_side")
            if (
                current.issue is not None
                and current.issue != "missing"
                or (
                    current.ms != move.clock_remaining_ms
                    or (
                        prev is not None
                        and previous_move is not None
                        and prev.ms != previous_move.clock_remaining_ms
                    )
                )
            ):
                flags.append("raw_canonical_disagreement")
            bounds = debit(prev, current, 0) if prev is not None else None
            if prev is not None:
                numeric = eligibility(prev, current, 0)
                if numeric != "eligible":
                    flags.append(numeric)
                if (prev.ms or 0) > 600_000 or (current.ms or 0) > 600_000:
                    flags.append("clock_above_allocation")
            record = {
                "ply": move.ply,
                "uci": move.uci,
                "phase": phases[index] if aligned and fen == chess.STARTING_FEN else "unknown",
                "previous_ply": previous_move.ply if previous_move else None,
                "previous": asdict(prev) if prev else None,
                "current": asdict(current),
                "previous_canonical_ms": previous_move.clock_remaining_ms
                if previous_move
                else None,
                "canonical_ms": move.clock_remaining_ms,
                "exclusions": flags,
                "debit_ms": None,
                "start_screen_ms": None,
                "debit_screen_ms": None,
                "pressure": None,
                "band": None,
            }
            if not flags and bounds is not None and prev is not None and prev.ms is not None:
                nominal, lower, upper = bounds
                step = prev.lexical_step
                start = (max(0, prev.ms - step), prev.ms + step)
                pressure, band = bands(start, (lower, upper))
                record.update(
                    debit_ms=nominal,
                    start_screen_ms=start,
                    debit_screen_ms=(lower, upper),
                    pressure=pressure,
                    band=band,
                )
            records.append(record)
    return {
        "source_id": source["id"],
        "provider_id": source["external_id"],
        "clock_provenance": "chess_com_primary_archive_pgn_clk",
        "control": game["time_control"],
        "provider_control": raw.get("time_control"),
        "pgn_control": headers.get("TimeControl"),
        "base_ms": game["initial_clock_ms"],
        "increment_ms": game["increment_ms"],
        "termination": reason,
        "game_exclusion": issue,
        "records": records,
    }
