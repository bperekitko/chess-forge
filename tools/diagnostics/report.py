"""Produce descriptive aggregates and evidence pointers."""

from collections import Counter, defaultdict
from statistics import mean


def result_for(headers, colour):
    return {
        "1/2-1/2": "draw",
        "1-0": "win" if colour == "white" else "loss",
        "0-1": "win" if colour == "black" else "loss",
    }.get(headers["Result"], "unknown")


def summarize(items, metadata, missing, selected):
    groups = defaultdict(Counter)
    clock = defaultdict(list)
    phases = defaultdict(list)
    patterns = defaultdict(list)
    evidence = []
    conversion = Counter()
    for game_id, item in items:
        headers, colour, rows = item
        result = result_for(headers, colour)
        opponent = headers.get("BlackElo" if colour == "white" else "WhiteElo", "")
        rating = str(int(opponent) // 200 * 200) if opponent.isdecimal() else "unknown"
        opening = headers.get("Opening") or headers.get("ECO") or "unknown"
        for axis, key in (("colour", colour), ("opening", opening), ("opponent_rating", rating)):
            groups[axis, key][result] += 1
        winning = any((row["best_eval"]["expected"] or 0) >= 0.9 for row in rows)
        if winning:
            conversion[result] += 1
        for row in rows:
            phases[row["phase"]].append(row)
            remaining = row["clock_before"]
            bucket = (
                "missing"
                if remaining is None
                else ("under 30s" if remaining < 30 else "30–119s" if remaining < 120 else "120s+")
            )
            clock[bucket].append(row)
            if row["flags"]:
                entry = dict(row, game_id=game_id, pgn=f"pgn/{game_id}.pgn")
                evidence.append(entry)
                for flag in row["flags"]:
                    patterns[row["phase"], flag].append([game_id, row["ply"]])
    evidence.sort(key=lambda row: (row["wdl_loss"] or 0, row["cp_loss"] or 0), reverse=True)
    # Represent several kinds of evidence before filling the sample by severity.
    positions = []
    used = set()
    for entry in evidence:
        tags = {(entry["phase"], flag) for flag in entry["flags"]}
        if tags - used:
            positions.append(entry)
            used.update(tags)
    positions.extend(entry for entry in evidence if entry not in positions)
    positions = positions[:25]

    def metrics(rows):
        result = {
            "positions": len(rows),
            "flags": dict(Counter(flag for row in rows for flag in row["flags"])),
        }
        for field in ("cp_loss", "wdl_loss"):
            values = [row[field] for row in rows if row[field] is not None]
            result[field] = {"n": len(values), "mean": mean(values) if values else None}
        return result

    all_rows = [row for rows in phases.values() for row in rows]
    missing.update(
        {
            "moves_without_clock_before": sum(row["clock_before"] is None for row in all_rows),
            "moves_without_clock_after": sum(row["clock_after"] is None for row in all_rows),
            "moves_without_native_wdl": sum(row["wdl_loss"] is None for row in all_rows),
        }
    )
    report = {
        "settings": metadata,
        "selected_games": selected,
        "analysed_games": len(items),
        "missing_or_excluded": dict(missing),
        "results": {
            axis: {key: counts for (kind, key), counts in groups.items() if kind == axis}
            for axis in ("colour", "opening", "opponent_rating", "time_control")
        },
        "phases": {key: metrics(rows) for key, rows in phases.items()},
        "clock_before_move": {key: metrics(rows) for key, rows in clock.items()},
        "results_when_engine_offered_winning_position": dict(conversion),
        "recurring_patterns": [
            {"phase": key[0], "flag": key[1], "count": len(refs), "evidence": refs[:10]}
            for key, refs in sorted(patterns.items(), key=lambda pair: -len(pair[1]))
            if len({ref[0] for ref in refs}) >= 2
        ],
        "methodology": "See tools/diagnostics/README.md for definitions and thresholds.",
        "limitations": [
            "WDL is a Stockfish model for engine play, not a calibrated human probability.",
            "Phase, forcing alternatives and conversion are heuristics requiring position review.",
            "Clock comparisons are descriptive and do not control for position complexity.",
            "Each incomplete run reports only completed games.",
        ],
        "evidence_file": "critical-positions.json",
    }
    return report, positions
