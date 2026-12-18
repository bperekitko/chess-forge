"""Read-only 09.6.2 experiment. Outputs contain private game evidence."""

import argparse
import json
import random
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from sqlite3 import Row, connect
from statistics import mean

import chess

from backend.modules.performance.evidence import rows
from backend.modules.performance.statistics import (
    MAJOR,
    bootstrap_interval,
    group_material,
    interval_bounds,
    ratio,
    recovery,
    session_blocks,
    source_score,
    termination,
    trigger,
)

from .performance_metrics import SCALE, first_opening, historical, select_run, verification
from .performance_revalidation import band_groups, join_games, sha, timing_window
from .performance_validation import inventory, write_private

PROTOCOL = Path(__file__).with_name("weakness_protocol.json")


def mate_moves(board):
    mates = []
    for move in list(board.legal_moves):
        board.push(move)
        if board.is_checkmate():
            mates.append(move)
        board.pop()
    return mates


def tactical_opportunities(board, played):
    if board.outcome(claim_draw=False) is not None:
        return {}
    immediate_mates = mate_moves(board)
    if immediate_mates:
        return {"missed_mate_in_one": played not in immediate_mates}

    # Count both sides of the outcome using all legal replies to candidate moves.
    response = {}
    for move in list(board.legal_moves):
        board.push(move)
        response[move] = (
            bool(mate_moves(board))
            and not board.is_seventyfive_moves()
            and not board.is_fivefold_repetition()
        )
        board.pop()
    if any(response.values()) and not all(response.values()):
        return {"allowed_mate_in_one": response[played]}
    return {}


def observation(game, run, move, error, severity, **extra):
    return {
        "game": game["id"],
        "run": run["id"] if run else None,
        "ply": move["ply"] if move else None,
        "before": move["before"] if move else None,
        "after": move["after"] if move else None,
        "error": error,
        "severity": severity if error else None,
        **extra,
    }


def metrics(items):
    observed = [r for r in items if r["error"] is not None]
    errors = [r for r in observed if r["error"]]
    severities = [r["severity"] for r in errors if r["severity"] is not None]
    by_game = defaultdict(list)
    for row in observed:
        by_game[row["game"]].append(row["error"])
    known, unknown, error = len(observed), len(items) - len(observed), len(errors)
    complete = len(severities) == error
    return {
        "known": known,
        "unknown": unknown,
        "success": known - error,
        "errors": error,
        "games": len(by_game),
        "error_games": len({r["game"] for r in errors}),
        "rate": ratio(error, known),
        "rate_bounds": interval_bounds(error, known, unknown),
        "game_weighted_rate": mean(map(mean, by_game.values())) if by_game else None,
        "severity": mean(severities) if severities and complete else None,
        "severity_count": len(severities),
        "cost": ratio(sum(severities), known) if complete else None,
    }


def uncertainty(items, games, protocol, minutes):
    totals = defaultdict(lambda: [0, 0, 0, 0])
    for row in items:
        if row["error"] is None:
            continue
        count = totals[row["game"]]
        count[0] += 1
        count[1] += bool(row["error"])
        if row["error"]:
            count[2] += row["severity"] or 0
            count[3] += row["severity"] is None
    blocks = [
        [sum(totals[g["id"]][i] for g in block) for i in range(4)]
        for block in session_blocks(games, lambda g: g, minutes)
    ]
    rng = random.Random(protocol["bootstrap_seed"])
    rates, costs = [], []
    for _ in range(protocol["bootstrap_replicates"]):
        sample = rng.choices(blocks, k=len(blocks))
        n, e, severity, missing = map(sum, zip(*sample, strict=True))
        if n:
            rates.append(e / n)
            if not missing:
                costs.append(severity / n)
    return {
        "blocks": len(blocks),
        "rate": bootstrap_interval(rates, protocol["bootstrap_replicates"]),
        "cost": bootstrap_interval(costs, protocol["bootstrap_replicates"]),
    }


def shadow_bands(summaries, floors, recurrence, cutoffs, minimum_coverage):
    """Compare gates on descriptive signals. The result cannot confirm a diagnosis."""
    medium_rate, high_rate, high_severity = cutoffs
    result = {}
    for key in ("opening", "endgame", "defensive", "conversion", "mate"):
        m = summaries[key]
        required_units = floors[0] if key == "conversion" else floors[1]
        if (
            m["games"] < floors[0]
            or m["known"] < required_units
            or m["known"] / (m["known"] + m["unknown"]) < minimum_coverage
        ):
            result[key] = "insufficient"
        elif m["error_games"] < recurrence or m["severity"] is None:
            result[key] = "low"
        elif m["rate"] * 100 >= high_rate and (
            key == "conversion" or m["severity"] >= high_severity
        ):
            result[key] = "high"
        elif m["rate"] * 100 >= medium_rate:
            result[key] = "medium"
        else:
            result[key] = "low"
    return result


def selection_bounds(bands):
    ordered = [
        sorted(k for k, band in bands.items() if band == level) for level in ("high", "medium")
    ]
    slots = 3
    guaranteed, possible = [], []
    for group in ordered:
        if slots <= 0:
            break
        possible += group
        if len(group) <= slots:
            guaranteed += group
        slots -= len(group)
    return {"bands": bands, "guaranteed": guaranteed, "possible": possible}


def load_replays(db, games):
    result = {}
    for game in games:
        record = rows(db, "game", id=game["id"])[0]
        board = chess.Board(record["initial_fen"])
        replay = {}
        for row in sorted(rows(db, "game_move", game_id=game["id"]), key=lambda r: r["ply"]):
            move = board.parse_uci(row["uci"])
            if board.turn == (game["color"] == "white"):
                replay[row["ply"]] = (
                    board.epd(),
                    board.san(move),
                    tactical_opportunities(board, move),
                )
            board.push(move)
        result[game["id"]] = replay
    return result


def episode_items(game, run, own, conversion, defense, items, coverage, recovery_examples):
    score, term = source_score(game), termination(game)
    items["forfeit"].append(
        observation(
            game,
            run,
            None,
            term == "time" and score == 0 if term != "unknown" and score is not None else None,
            1,
            term=term,
            score=score,
        )
    )
    status, ply = trigger(own, lambda b: b >= conversion)
    coverage[f"conversion_trigger_{status}"] += 1
    by_ply = {m["ply"]: m for m in own}
    if ply is not None:
        row = observation(
            game,
            run,
            by_ply[ply],
            score != 1 if score is not None else None,
            1,
            term=term,
            score=score,
        )
        items["conversion"].append(row)
        if term not in ("time", "administrative"):
            items["conversion_filtered"].append(row)
        if row["error"]:
            # A temporal association only. Never count it as corroborated attribution.
            row["later_crossings"] = [
                m["ply"]
                for m in own
                if m["ply"] >= ply
                and m["loss"] is not None
                and m["before"][0] >= conversion > m["after"][0]
            ]
    status, ply = trigger(own, lambda b: b <= defense)
    coverage[f"recovery_trigger_{status}"] += 1
    if ply is not None:
        trace = {int(index): value for index, value in run["trace"].items()}
        outcome, crossing, actor, gap, swing = recovery(trace, ply, game["plies"], by_ply.keys())
        row = observation(
            game,
            run,
            by_ply[ply],
            outcome == "no" if outcome != "unknown" else None,
            1,
            crossing=crossing,
            crossing_position=trace.get(crossing),
            actor=actor,
            gap=gap,
            swing_pp=swing * 100 / SCALE if swing is not None else None,
        )
        items["recovery"].append(row)
        if crossing is not None:
            recovery_examples[actor].append(row)


def gather(games, profile, replays, protocol, loss_pp, conversion_pct, defense_pct):
    items = defaultdict(list)
    coverage = Counter()
    groups = defaultdict(list)
    recovery_examples = defaultdict(list)
    threshold = loss_pp * SCALE / 100
    defense = defense_pct * SCALE / 100
    conversion = conversion_pct * SCALE / 100
    for game in games:
        gid = game["id"]
        run = select_run(game["profiles"].get(profile, ()))
        own = run["moves"] if run else []
        replay = replays[gid]
        coverage["source_moves"] += len(replay)
        coverage["selected_games"] += bool(run)
        coverage["selected_moves"] += len(own)
        coverage[f"color_{game['color']}"] += 1
        coverage[f"selected_color_{game['color']}"] += bool(run)
        coverage["missing_before"] += sum(m["before"] is None for m in own)
        by_ply = {m["ply"]: m for m in own}
        shape, event = first_opening(own, threshold)
        first = next((m for m in own if (m["ply"] + 1) // 2 == event), None)
        items["opening_episode"].append(
            observation(game, run, first, shape == "event" if shape != "unknown" else None, 1)
        )
        episode_items(game, run, own, conversion, defense, items, coverage, recovery_examples)
        opening_prefix = True
        for ply, (position, san, tactics) in replay.items():
            m = by_ply.get(ply)
            loss = None if m is None else m["loss"]
            severity = loss * 100 / SCALE if loss is not None else None
            for key, error in tactics.items():
                row = observation(
                    game,
                    run,
                    m or {"ply": ply, "before": None, "after": None},
                    error,
                    severity,
                    san=san,
                    position=position,
                )
                items[key].append(row)
                items["mate"].append(row)
            if m is None:
                continue
            coverage[f"phase_{m['phase']}"] += 1
            coverage[f"pairs_{m['phase']}"] += loss is not None
            coverage["labels"] += m["label"] is not None
            coverage["same_root"] += m["same_root"] is not None and m["status"] == "verified"
            error = loss >= threshold if loss is not None else None
            row = observation(game, run, m, error, severity, san=san, position=position)
            opening_prefix &= m["phase"] == "opening"
            if opening_prefix:
                items["opening"].append(row)
                groups[("opening", str((game["color"], position)))].append(row)
            if m["phase"] == "endgame":
                items["endgame"].append(row)
                groups[("endgame_exact", str(m["material"]))].append(row)
                groups[("endgame_group", str(group_material(m["material"])))].append(row)
            if m["before"] and m["before"][0] <= defense:
                items["defensive"].append(row)
            alternative = m["alternatives"]
            if alternative:
                pid, values, depth, width, legal = alternative
                if [depth, width, len(values)] == protocol["calculation_alternatives"]:
                    items["calculation_tier"].append(
                        {
                            **row,
                            "alternative_position": pid,
                            "values": values,
                            "full_root": len(values) == legal,
                        }
                    )
            if m["phase"] == "middlegame":
                items["strategy_screen"].append(row)
            if m["label"] is not None:
                coverage["major_labels"] += m["label"] in MAJOR
                coverage["label_screen_disagreement"] += (m["label"] in MAJOR) != error
    return items, coverage, groups, recovery_examples


def shadow_attribution(items, summaries, order, floors, minimum_coverage):
    owners = {}
    attributed = dict(summaries)
    for key in order:
        assigned = []
        for row in items[key]:
            event = (row["game"], row["ply"])
            if row["error"] and owners.setdefault(event, key) != key:
                assigned.append({**row, "error": False, "severity": None})
            else:
                assigned.append(row)
        attributed[key] = metrics(assigned)
    return selection_bounds(shadow_bands(attributed, *floors, minimum_coverage))


def overlap(items):
    labels = defaultdict(set)
    for key in ("mate", "opening", "endgame", "defensive"):
        for row in items[key]:
            if row["error"]:
                labels[(row["game"], row["ply"])].add(key)
    patterns = Counter("+".join(sorted(keys)) for keys in labels.values())
    precedence = ("mate", "opening", "endgame", "defensive")
    alternatives = ("mate", "defensive", "opening", "endgame")
    return {
        "patterns": patterns,
        "unique": len(labels),
        "labels": sum(map(len, labels.values())),
        "primary": {
            name: Counter(next(key for key in order if key in keys) for keys in labels.values())
            for name, order in (("phase_first", precedence), ("defense_first", alternatives))
        },
        "examples": [
            {"game": gid, "ply": ply, "labels": sorted(keys)}
            for (gid, ply), keys in labels.items()
            if len(keys) > 1
        ][:8],
        "conversion_with_later_crossing": sum(
            bool(row.get("later_crossings")) for row in items["conversion"]
        ),
        "conversion_crossings_also_labelled": sum(
            any((row["game"], ply) in labels for ply in row.get("later_crossings", []))
            for row in items["conversion"]
        ),
    }


def evaluate(games, clocks, profile, replays, protocol, *, sensitivity):
    thresholds = [
        (
            protocol["loss_pp"][0],
            protocol["conversion_before_pct"][0],
            protocol["defense_before_pct"][0],
        )
    ]
    if sensitivity:
        loss, conversion, defense = thresholds[0]
        thresholds += [(v, conversion, defense) for v in protocol["loss_pp"][1:]]
        thresholds += [(loss, v, defense) for v in protocol["conversion_before_pct"][1:]]
        thresholds += [(loss, conversion, v) for v in protocol["defense_before_pct"][1:]]
    thresholds_out = []
    floors = [
        values[0]
        for values in (
            protocol["move_floors"],
            protocol["minimum_error_games"],
            protocol["priority_cutoffs"],
        )
    ]
    for index, (loss, conversion, defense) in enumerate(thresholds):
        items, coverage, groups, recovery_examples = gather(
            games,
            profile,
            replays,
            protocol,
            loss,
            conversion,
            defense,
        )
        summary = {k: metrics(v) for k, v in items.items()}
        for key in ("mate", "opening", "endgame", "defensive", "conversion"):
            summary.setdefault(key, metrics([]))
        entry = {
            "thresholds": [loss, conversion, defense],
            "metrics": summary,
            "overlap": overlap(items),
            "coverage": coverage,
            "shadow": selection_bounds(
                shadow_bands(summary, *floors, protocol["minimum_known_fraction"])
            ),
        }
        thresholds_out.append(entry)
        if index:
            continue
        known_clocks, *_ = join_games(games, clocks, profile)
        clock_groups = band_groups(
            known_clocks, clocks_protocol()["pressure"][0], clocks_protocol()["thinking"][0]
        )
        for band, records in clock_groups.items():
            if band.startswith("ambiguous"):
                continue
            game_map = {g["id"]: g for g in games}
            clock_rows = [
                observation(
                    game_map[gid],
                    select_run(game_map[gid]["profiles"][profile]),
                    m,
                    m["loss"] >= loss * SCALE / 100,
                    m["loss"] * 100 / SCALE,
                )
                for gid, m in records
            ]
            summary[f"clock_{band}"] = metrics(clock_rows)
            items[f"clock_{band}"] = clock_rows
        entry["uncertainty"] = {
            k: [
                uncertainty(v, games, protocol, minutes)
                for minutes in (None, protocol["session_minutes"])
            ]
            for k, v in items.items()
            if k not in ("strategy_screen", "calculation_tier")
        }
        entry["groups"] = {
            family: {key: metrics(value) for (kind, key), value in groups.items() if kind == family}
            for family in ("opening", "endgame_exact", "endgame_group")
        }
        entry["examples"] = {
            k: {
                outcome: [r for r in v if r["error"] is expected][:3]
                for outcome, expected in (("error", True), ("success", False), ("unknown", None))
            }
            for k, v in items.items()
        }
        entry["examples"]["recovery_crossings"] = {
            key: value[:3] for key, value in recovery_examples.items()
        }
        entry["examples"]["conversion_link_candidates"] = [
            row for row in items["conversion"] if row.get("later_crossings")
        ][:3]
        entry["rows"] = items
        entry["attribution_shadow"] = {
            "phase_first": shadow_attribution(
                items,
                summary,
                ("mate", "opening", "endgame", "defensive"),
                floors,
                protocol["minimum_known_fraction"],
            ),
            "defense_first": shadow_attribution(
                items,
                summary,
                ("mate", "defensive", "opening", "endgame"),
                floors,
                protocol["minimum_known_fraction"],
            ),
        }
        entry["gate_grid"] = []
        if sensitivity:
            for i, variants in enumerate(
                (
                    protocol["move_floors"],
                    protocol["minimum_error_games"],
                    protocol["priority_cutoffs"],
                )
            ):
                for variant in variants[1:]:
                    args = floors.copy()
                    args[i] = variant
                    entry["gate_grid"].append(
                        {
                            "dimension": i,
                            "value": variant,
                            **selection_bounds(
                                shadow_bands(summary, *args, protocol["minimum_known_fraction"])
                            ),
                        }
                    )
    move_rows = [
        (g["id"], m)
        for g in games
        if (run := select_run(g["profiles"].get(profile, ())))
        for m in run["moves"]
    ]
    return {
        "thresholds": thresholds_out,
        "verification": verification(move_rows),
        "timing": timing_window(games, clocks, profile, clocks_protocol(), sensitivity=sensitivity),
    }


def clocks_protocol():
    return json.loads(PROTOCOL.with_name("performance_protocol.json").read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("performance", type=Path)
    parser.add_argument("clocks", type=Path)
    parser.add_argument("membership", type=Path, help="Frozen game ID to selected run ID JSON")
    parser.add_argument("output", type=Path)
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL.read_text())
    manifest = json.loads(args.performance.read_text())
    if sha(args.snapshot) != manifest["snapshot_sha256"]:
        raise ValueError("Snapshot differs from the frozen Performance input")
    clock_manifest = json.loads(args.clocks.read_text())
    if sha(args.snapshot) != clock_manifest["snapshot_sha256"]:
        raise ValueError("Snapshot differs from the frozen clock input")
    membership = json.loads(args.membership.read_text())
    split = "development" if args.development else "holdout"
    if membership.keys() != set(manifest[split]) or set(manifest["development"]).intersection(
        manifest["holdout"]
    ):
        raise ValueError("Frozen cohort membership mismatch")
    (profile,) = manifest["profiles"]
    games = [g for g in manifest["games"] if g["id"] in membership]
    for game in games:
        run = select_run(game["profiles"].get(profile, ()))
        if membership[game["id"]] != (run["id"] if run else None):
            raise ValueError("Frozen run membership mismatch")
    frame = set(manifest["development"] + manifest["holdout"])
    prior_period = None
    prior = []
    if split == "holdout":
        prior, prior_period = historical(
            [g for g in manifest["games"] if g["id"] in frame], manifest["cutoff"]
        )
    with closing(connect(args.snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        replays = load_replays(db, games + prior)
    clocks = {g["game_id"]: g for g in clock_manifest["games"] if g["is_primary"]}
    result = evaluate(games, clocks, profile, replays, protocol, sensitivity=args.development)
    if prior:
        historic_items, historic_coverage, _, _ = gather(
            prior,
            profile,
            replays,
            protocol,
            protocol["loss_pp"][0],
            protocol["conversion_before_pct"][0],
            protocol["defense_before_pct"][0],
        )
        result["historical_prior"] = {
            "period": prior_period,
            "games": len(prior),
            "coverage": historic_coverage,
            "metrics": {key: metrics(value) for key, value in historic_items.items()},
        }
    write_private(
        args.output,
        {
            "inputs": {
                name: sha(getattr(args, name))
                for name in ("snapshot", "performance", "clocks", "membership")
            },
            "protocol": sha(PROTOCOL),
            "inventory": inventory(manifest["games"]),
            "cohort_inventory": inventory(games),
            **result,
        },
    )


if __name__ == "__main__":
    main()
