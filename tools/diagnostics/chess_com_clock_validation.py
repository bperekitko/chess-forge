"""Audit imported Chess.com clock evidence without accessing analysis or engine tables."""

import argparse
import hashlib
import io
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import chess
import chess.pgn

CLOCK_TAG = re.compile(r"\[%clk\b")
CLOCK_VALUE = re.compile(r"\[%clk\s+(\d{1,6}):([0-5]\d):([0-5]\d)(?:\.(\d{1,3}))?\s*\]")
CONTROL = re.compile(r"([0-9]{1,8})(?:\+([0-9]{1,8}))?")
ENDINGS = {
    "agreed": "agreement",
    "checkmated": "checkmate",
    "insufficient": "insufficient",
    "repetition": "repetition",
    "resigned": "resignation",
    "stalemate": "stalemate",
    "timeout": "timeout",
    "abandoned": "abandonment",
    "timevsinsufficient": "timeout_draw",
    "50move": "fifty_move",
}
NORMAL_DRAW = {"agreed", "insufficient", "repetition", "stalemate", "50move"}
REVIEW = {"timeout", "timeout_draw"}


@dataclass(frozen=True)
class Clock:
    ms: int | None
    digits: int | None
    issue: str | None = None

    @property
    def lexical_step(self) -> int:
        return 10 ** (3 - self.digits) if self.digits is not None else 0


def parse_clock(comment: str) -> Clock:
    tags = list(CLOCK_TAG.finditer(comment))
    if not tags:
        return Clock(None, None, "missing")
    matches = [CLOCK_VALUE.match(comment, tag.start()) for tag in tags]
    if any(match is None for match in matches):
        return Clock(None, None, "malformed")
    if len(matches) != 1:
        return Clock(None, None, "multiple")
    match = matches[0]
    assert match is not None
    hours, minutes, seconds, fraction = match.groups()
    fraction = fraction or ""
    ms = 1000 * (3600 * int(hours) + 60 * int(minutes) + int(seconds))
    return Clock(ms + int(fraction.ljust(3, "0")), len(fraction))


def control_pair(value: object) -> tuple[int, int] | None:
    match = CONTROL.fullmatch(value) if isinstance(value, str) else None
    if match is None or int(match[1]) <= 0:
        return None
    return int(match[1]) * 1000, int(match[2] or 0) * 1000


def ending(raw: dict[str, str | None], result: str | None) -> str:
    states = (raw.get("white"), raw.get("black"))
    if result in {"1-0", "0-1"}:
        winner = int(result == "0-1")
        loser = states[1 - winner]
        if states[winner] == "win" and loser in {"checkmated", "resigned", "timeout", "abandoned"}:
            return ENDINGS[loser]
    if result == "1/2-1/2":
        if states[0] == states[1] and states[0] in NORMAL_DRAW:
            return ENDINGS[states[0]]
        if "timevsinsufficient" in states and set(states) <= {"timeout", "timevsinsufficient"}:
            return "timeout_draw"
    return "unknown"


def debit(previous: Clock, current: Clock, increment: int) -> tuple[int, int, int] | None:
    if previous.ms is None or current.ms is None:
        return None
    nominal = previous.ms + increment - current.ms
    grid = max(previous.lexical_step, current.lexical_step)
    return nominal, nominal - grid, nominal + grid


def eligibility(previous: Clock, current: Clock, increment: int) -> str:
    for name, clock in (("current", current), ("previous", previous)):
        if clock.issue:
            return f"{name}_{clock.issue}"
    bounds = debit(previous, current, increment)
    assert bounds is not None and current.ms is not None and previous.ms is not None
    nominal, lower, upper = bounds
    if previous.ms <= 0 or current.ms <= 0:
        return "zero_clock_endpoint"
    if upper < 0:
        return "negative_beyond_lexical_step"
    if nominal < 0:
        return "negative_near_lexical_step"
    if current.ms < increment:
        return "below_earned_increment"
    if lower <= 0:
        return "near_zero"
    return "eligible"


def make_snapshot(source: Path, destination: Path) -> None:
    # Exclusive creation also prevents using the live database as the destination.
    with open(destination, "xb", opener=private_open):
        pass
    with (
        closing(
            sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        ) as src,
        closing(sqlite3.connect(destination, timeout=5)) as dst,
    ):
        src.execute("PRAGMA query_only=ON")
        src.backup(dst, pages=128)
        dst.execute("PRAGMA journal_mode=DELETE")


def read_pgn(text: str) -> tuple[dict[str, str], str, list[tuple[bool, int, str, Clock]]]:
    stream = io.StringIO(text)
    parsed = chess.pgn.read_game(stream)
    if parsed is None or parsed.errors or stream.read().strip():
        raise ValueError("Invalid or multiple PGN records")
    board = parsed.board()
    moves = []
    for node in parsed.mainline():
        if node.move not in board.legal_moves:
            raise ValueError("Illegal PGN main-line move")
        moves.append(
            (
                board.turn,
                board.fullmove_number,
                node.move.uci(),
                parse_clock(" ".join(node.comments)),
            )
        )
        board.push(node.move)
    return dict(parsed.headers), parsed.board().fen(en_passant="fen"), moves


def audit_game(game: Any, source: Any, canonical: list[Any]) -> dict[str, Any]:
    metadata = json.loads(source["source_metadata"] or "{}") or {}
    raw = metadata.get("provider") or {}
    outcomes = {side: (raw.get(side) or {}).get("result") for side in ("white", "black")}
    reason = ending(outcomes, game["result"])
    pgn = source["original_pgn"] or ""
    try:
        headers, fen, raw_moves = read_pgn(pgn)
    except ValueError:
        headers, fen, raw_moves = {}, "", []
    raw_control = control_pair(raw.get("time_control"))
    header_control = control_pair(headers.get("TimeControl"))
    stored_control = control_pair(game["time_control"])
    game_issue = None
    if not pgn or raw.get("pgn") != pgn:
        game_issue = "missing_or_conflicting_pgn"
    elif not fen or [move[2] for move in raw_moves] != [move["uci"] for move in canonical]:
        game_issue = "mainline_mismatch"
    elif fen != chess.STARTING_FEN or game["initial_fen"] != fen or raw.get("rules") != "chess":
        game_issue = "unsupported_start_or_rules"
    elif raw.get("time_class") not in {"bullet", "blitz", "rapid", "live"}:
        game_issue = "unsupported_time_class"
    elif not raw_control or raw_control != header_control or raw_control != stored_control:
        game_issue = "unsupported_or_conflicting_control"
    elif raw_control[0] != game["initial_clock_ms"] or (
        (game["increment_ms"] if game["increment_ms"] is not None else 0) != raw_control[1]
    ):
        game_issue = "conflicting_canonical_credit"
    elif reason == "unknown" or headers.get("Result") != game["result"]:
        game_issue = "unsupported_or_conflicting_result"
    elif not game["included_in_diagnostics"]:
        game_issue = "diagnostic_exclusion"
    increment = raw_control[1] if raw_control else None
    records = []
    for index, row in enumerate(canonical):
        ply = index + 1
        color = (
            "white" if (game["initial_fen"] or chess.STARTING_FEN).split()[1] == "w" else "black"
        )
        if index % 2:
            color = "black" if color == "white" else "white"
        current = raw_moves[index][3] if index < len(raw_moves) else Clock(None, None, "missing")
        previous = raw_moves[index - 2][3] if 2 <= index < len(raw_moves) else None
        first = index < 2
        final = index == len(canonical) - 1
        last_for_side = index >= len(canonical) - 2
        canonical_ms = row["clock_remaining_ms"]
        matches = current.ms == canonical_ms and current.issue in (None, "missing")
        previous_matches = (
            previous is not None and previous.ms == canonical[index - 2]["clock_remaining_ms"]
        )
        candidate = (
            debit(previous, current, increment)
            if (
                previous is not None
                and increment is not None
                and matches
                and previous_matches
                and game_issue in (None, "diagnostic_exclusion")
            )
            else None
        )
        first_nominal = (
            sum(raw_control) - current.ms
            if first and raw_control is not None and current.ms is not None
            else None
        )
        flags = []
        if game_issue:
            flags.append(game_issue)
        if reason == "abandonment":
            flags.append("abandonment_game")
        if first:
            flags.append("first_for_side")
        if final:
            flags.append("final_recorded_ply")
        if reason in REVIEW and last_for_side:
            flags.append("timeout_last_for_side")
        if not matches or (previous is not None and not previous_matches):
            flags.append("raw_canonical_disagreement")
        if previous is not None and increment is not None:
            numeric = eligibility(previous, current, increment)
            if numeric != "eligible":
                flags.append(numeric)
        coverage = "excluded" if flags else ("increment_candidate" if increment else "eligible")
        records.append(
            {
                "ply": ply,
                "move": (ply + 1) // 2,
                "color": color,
                "user": color == game["user_color"],
                "uci": row["uci"],
                "raw": asdict(current),
                "canonical_ms": canonical_ms,
                "matches": matches,
                "first_nominal_ms": first_nominal,
                "final": final,
                "last_for_side": last_for_side,
                "debit_ms": candidate,
                "coverage": coverage,
                "flags": flags,
                "canonical_emt": row["elapsed_ms"],
                "pgn_move": raw_moves[index][1] if index < len(raw_moves) else None,
            }
        )
    return {
        "game_id": game["id"],
        "source_id": source["id"],
        "profile_id": game["profile_id"],
        "control": game["time_control"],
        "termination": reason,
        "provider_results": outcomes,
        "date": game["played_on"],
        "user_color": game["user_color"],
        "result": game["result"],
        "game_issue": game_issue,
        "records": records,
        "is_primary": source["id"] == game["primary_source_id"],
        "pgn_matches_payload": bool(pgn and raw.get("pgn") == pgn),
    }


def freeze(snapshot: Path) -> dict[str, Any]:
    with snapshot.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    with closing(sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        games = []
        sources = db.execute(
            "SELECT * FROM game_source WHERE provider='chess_com' ORDER BY game_id, id"
        ).fetchall()
        for source in sources:
            game = db.execute("SELECT * FROM game WHERE id=?", (source["game_id"],)).fetchone()
            moves = db.execute(
                "SELECT uci, clock_remaining_ms, elapsed_ms FROM game_move "
                "WHERE game_id=? ORDER BY ply",
                (game["id"],),
            ).fetchall()
            games.append(audit_game(game, source, moves))
    return {"snapshot_sha256": sha, "games": games}


def summarize(manifest: dict[str, Any]) -> dict[str, Any]:
    cohorts: dict[str, defaultdict[str, Counter[str]]] = {
        key: defaultdict(Counter) for key in ("control", "termination", "move", "all")
    }
    issues: Counter[str] = Counter()
    overlap: Counter[str] = Counter()
    precision: Counter[str] = Counter()
    alignment: Counter[str] = Counter()
    anomalies = []
    boundary_samples: defaultdict[str, list[int]] = defaultdict(list)
    numeric: defaultdict[str, Counter[str]] = defaultdict(Counter)
    forfeits: Counter[str] = Counter()
    games = manifest["games"]
    selection: dict[str, Any] = {}
    for g in games:
        existing = selection.get(g["game_id"])
        if existing is None or g["is_primary"]:
            selection[g["game_id"]] = g
    for g in selection.values():
        legal_clocks = [r for r in g["records"] if r["raw"]["ms"] is not None]
        alignment.update(
            {
                "games": 1,
                "raw_pgn_payload_agreement_games": int(g["pgn_matches_payload"]),
                "all_plies_match_games": int(all(r["matches"] for r in g["records"])),
                "games_with_all_numeric_clocks": int(len(legal_clocks) == len(g["records"])),
            }
        )
        if g["termination"] == "timeout":
            loser = "white" if g["provider_results"]["white"] == "timeout" else "black"
            forfeits["decisive_timeout"] += 1
            forfeits["player_timeout_loss"] += loser == g["user_color"]
            if g["records"]:
                forfeits["last_recorded_move_winner"] += g["records"][-1]["color"] != loser
                last_loser = next((r for r in reversed(g["records"]) if r["color"] == loser), None)
                if last_loser and last_loser["raw"]["ms"] is not None:
                    boundary_samples["timeout_loser_last_recorded_clock"].append(
                        last_loser["raw"]["ms"]
                    )
        cohorts["control"][g["control"]]["games"] += 1
        cohorts["termination"][g["termination"]]["games"] += 1
        for r in g["records"]:
            raw = r["raw"]
            alignment.update(
                {
                    "plies": 1,
                    "numeric_raw": int(raw["ms"] is not None),
                    "numeric_canonical": int(r["canonical_ms"] is not None),
                    "match_numeric": int(r["matches"] and raw["ms"] is not None),
                    "match_missing": int(r["matches"] and raw["issue"] == "missing"),
                    "raw_missing": int(raw["issue"] == "missing"),
                    "mismatch": int(not r["matches"]),
                    "canonical_emt": int(r["canonical_emt"] is not None),
                }
            )
            if raw["digits"] is not None:
                precision[str(raw["digits"])] += 1
                precision["non_decisecond_grid"] += raw["ms"] % 100 != 0
            control = g["control"]
            if r["first_nominal_ms"] is not None:
                boundary_samples[f"{control}/first_nominal"].append(r["first_nominal_ms"])
            if r["final"] and raw["ms"] is not None:
                boundary_samples[f"{control}/{g['termination']}/final_clock"].append(raw["ms"])
            if r["debit_ms"] is not None:
                nominal = r["debit_ms"][0]
                numeric[control].update(
                    {
                        "pairs": 1,
                        "negative": int(nominal < 0),
                        "zero": int(nominal == 0),
                        "debit_100ms": int(nominal == 100),
                    }
                )
                if r["final"]:
                    boundary_samples[f"{control}/final_nominal"].append(nominal)
                if r["flags"] == ["near_zero"]:
                    numeric[control]["near_zero_only"] += 1
                    numeric[control]["passes_with_uniform_100ms_step"] += nominal > 100
                pair = control_pair(control)
                if pair and pair[1] > 0:
                    numeric[control]["rises"] += nominal < pair[1]
            if r["flags"] and any(
                flag.startswith(("negative", "raw_canonical", "zero_clock")) for flag in r["flags"]
            ):
                anomalies.append([g["game_id"], r["ply"], r["flags"], r["debit_ms"]])
            for side in ("both", "player") if r["user"] else ("both",):
                for key, group in (
                    ("control", g["control"]),
                    ("termination", g["termination"]),
                    ("move", str(r["move"])),
                    ("all", "all"),
                ):
                    counts = cohorts[key][f"{side}/{group}"]
                    counts["moves"] += 1
                    counts[r["coverage"]] += 1
                if r["flags"]:
                    issues[f"{side}/{r['flags'][0]}"] += 1
                    overlap.update(f"{side}/{f}" for f in r["flags"])
    return {
        "snapshot_sha256": manifest["snapshot_sha256"],
        "sources": len(games),
        "profiles": len({g["profile_id"] for g in selection.values()}),
        "coverage": cohorts,
        "exclusive_exclusions": issues,
        "overlapping_exclusions": overlap,
        "alignment": alignment,
        "fraction_digits": precision,
        "pair_audit": numeric,
        "boundary_samples_ms": {
            k: {"count": len(v), "min": min(v), "max": max(v)} for k, v in boundary_samples.items()
        },
        "forfeits": forfeits,
        "anomalies": anomalies,
    }


def private_open(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["snapshot", "freeze", "summarize"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "snapshot":
        make_snapshot(args.input, args.output)
        return
    result = (
        freeze(args.input)
        if args.command == "freeze"
        else summarize(json.loads(args.input.read_text()))
    )
    with open(args.output, "x", encoding="utf-8", opener=private_open) as output:
        json.dump(result, output, sort_keys=True, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
