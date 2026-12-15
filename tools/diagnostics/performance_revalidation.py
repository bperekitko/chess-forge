"""Reevaluate the original performance cohorts with archived 10+0 clock debits."""

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from .performance_evidence import SCALE
from .performance_metrics import (
    MAJOR,
    band_difference,
    clock_bands,
    percentile,
    select_run,
    state,
)
from .performance_validation import evaluate, primary_frame, write_private

CONTRASTS = (("pressure", "normal"), ("rapid", "intermediate"), ("prolonged", "intermediate"))
METRICS = ("loss", "major")


def restore_split(original, current):
    current_games = {g["id"]: g for g in current["games"]}
    result = dict(current)
    excluded = {}
    seen = set()
    for cohort in ("development", "holdout"):
        retained = []
        removed = Counter()
        for gid in original[cohort]:
            if gid in seen:
                raise ValueError("Frozen cohort repeats a canonical game")
            seen.add(gid)
            game = current_games.get(gid)
            if game is None:
                removed["missing_game"] += 1
            elif not primary_frame(game) or not game["date"]:
                removed["no_longer_in_frame"] += 1
            else:
                earlier = game["date"] < original["cutoff"]
                if earlier != (cohort == "development"):
                    raise ValueError("Game date crossed the original boundary")
                retained.append(gid)
        result[cohort] = retained
        excluded[cohort] = removed
    result.update(
        {
            "protocol": original["protocol"],
            "cutoff": original["cutoff"],
            "profiles": original["profiles"],
            "excluded": excluded,
            "new_frame_games": sum(
                primary_frame(g) and g["id"] not in seen for g in current_games.values()
            ),
        }
    )
    return result


def clocks_for_game(game, clock_game):
    if clock_game is None or clock_game["control"] != "600" or not clock_game["is_primary"]:
        return [], Counter({"clock_source_unavailable": len(game["clocks"])})
    records = {r["ply"]: r for r in clock_game["records"]}
    valid = []
    exclusions = Counter()
    for r in records.values():
        if not r["user"]:
            continue
        if r["coverage"] != "eligible":
            exclusions.update(r["flags"][:1] or ["ineligible_archive_pair"])
            continue
        previous = records[r["ply"] - 2]["raw"]
        step = 10 ** (3 - previous["digits"])
        start = previous["ms"]
        nominal, lo, hi = r["debit_ms"]
        valid.append((r["ply"], (max(0, start - step), start + step), (lo, hi), nominal))
    return valid, exclusions


def join_games(games, clocks, profile):
    evidence = []
    coverage = Counter()
    exclusions = Counter()
    phase_times = defaultdict(list)
    source_clocks = []
    for game in games:
        run = select_run(game["profiles"].get(profile, ()))
        coverage["source_moves"] += len(game["clocks"])
        archived, reasons = clocks_for_game(game, clocks.get(game["id"]))
        exclusions.update(reasons)
        coverage["valid_debits"] += len(archived)
        source_clocks += [(start, debit, nominal) for _, start, debit, nominal in archived]
        coverage["games_with_debits"] += bool(archived)
        if not run:
            continue
        moves = {m["ply"]: m for m in run["moves"]}
        coverage["with_run_moves"] += len(moves)
        coverage["full_game_clock_phase"] += bool(moves) and len(archived) == len(moves)
        for ply, start, debit, nominal in archived:
            move = moves.get(ply)
            if move is None:
                continue
            coverage["with_phase"] += 1
            phase_times[move["phase"]].append((game["id"], nominal))
            if move["flags"]:
                phase_times["targeted_positions"].append((game["id"], nominal))
            if move["loss"] is not None:
                evidence.append((game["id"], start, debit, move))
                coverage["joint_loss"] += 1
                coverage["joint_major"] += move["label"] is not None
                coverage["joint_multipv"] += bool(move["alternatives"])
    phase_summary = {
        phase: {
            "moves": len(items),
            "games": len({g for g, _ in items}),
            "mean_debit_s": mean(x for _, x in items) / 1000,
        }
        for phase, items in phase_times.items()
    }
    return evidence, source_clocks, coverage, exclusions, phase_summary


def band_groups(evidence, pressure, thinking):
    grouped = defaultdict(list)
    for gid, start, debit, move in evidence:
        for index, band in enumerate(clock_bands(start, debit, 600000, 0, pressure, thinking)):
            grouped[band if band is not None else f"ambiguous_{index}"].append((gid, move))
    return grouped


def value(metric, move):
    if metric == "loss":
        return move["loss"] / SCALE
    if move["label"] is not None:
        return int(move["label"] in MAJOR)
    return None


def measurements(grouped, left, right, metric):
    result = band_difference(grouped, left, right, lambda m: value(metric, m))
    result["bands"] = []
    for band in (left, right):
        items = [(gid, value(metric, m)) for gid, m in grouped.get(band, ())]
        vals = [v for _, v in items if v is not None]
        result["bands"].append(
            {
                "count": len(vals),
                "games": len({gid for gid, v in items if v is not None}),
                "mean": mean(vals) if vals else None,
            }
        )
    common_counts = [0, 0]
    for counts in result["strata"].values():
        if all(counts):
            for i, count in enumerate(counts):
                common_counts[i] += count
    result["common_counts"] = common_counts
    result["adjusted_supported"] = all(
        count >= 100 and games >= 20
        for count, games in zip(common_counts, result["common_games"], strict=True)
    )
    return result


def tally(grouped, left, right, metric):
    by_game = defaultdict(Counter)
    for index, band in enumerate((left, right)):
        for gid, move in grouped.get(band, ()):
            rating = value(metric, move)
            if rating is not None:
                key = (move["phase"], state(move["before"][0]), index)
                by_game[gid][(key, "count")] += 1
                by_game[gid][(key, "sum")] += rating
    return by_game


def contrast(counts):
    strata = {key[:2] for key, _ in counts}
    totals = [0, 0]
    sums = [0.0, 0.0]
    common = adjusted = 0.0
    for phase, status in sorted(strata):
        ns = [counts[((phase, status, i), "count")] for i in range(2)]
        sums_by_group = [counts[((phase, status, i), "sum")] for i in range(2)]
        for i in range(2):
            totals[i] += ns[i]
            sums[i] += sums_by_group[i]
        if all(ns):
            common += sum(ns)
            adjusted += sum(ns) * (sums_by_group[0] / ns[0] - sums_by_group[1] / ns[1])
    return [
        sums[0] / totals[0] - sums[1] / totals[1] if all(totals) else None,
        adjusted / common if common else None,
    ]


def bootstrap_timing(grouped, games, protocol):
    rng = random.Random(protocol["bootstrap_seed"])
    keys = [(left, right, metric) for left, right in CONTRASTS for metric in METRICS]
    tallies = {key: tally(grouped, *key) for key in keys}
    samples = {key: [[], []] for key in keys}
    game_ids = [g["id"] for g in games]
    for _ in range(protocol["bootstrap_replicates"]):
        weights = Counter(rng.choices(game_ids, k=len(game_ids)))
        for key in keys:
            counts = Counter()
            for gid, fields in tallies[key].items():
                weight = weights[gid]
                if weight:
                    for field, number in fields.items():
                        counts[field] += weight * number
            for values, measured in zip(samples[key], contrast(counts), strict=True):
                if measured is not None:
                    values.append(measured)
    intervals = {}
    for key, sample in samples.items():
        intervals["/".join(key)] = []
        for values in sample:
            values.sort()
            bounds = (
                [percentile(values, p) for p in (0.025, 0.975)]
                if (len(values) >= 0.95 * protocol["bootstrap_replicates"])
                else None
            )
            intervals["/".join(key)].append({"defined": len(values), "interval": bounds})
    return intervals


def multipv_groups(grouped):
    result = defaultdict(lambda: defaultdict(list))
    for band, moves in grouped.items():
        for gid, m in moves:
            if not m["alternatives"]:
                continue
            _, values, depth, width, legal = m["alternatives"]
            q = sum(max(values) - v <= 60 for v in values)
            key = str((depth, width, len(values), legal == len(values)))
            move = dict(m, phase=f"{m['phase']}/{'one' if q == 1 else 'multiple'}")
            result[key][band].append((gid, move))
    return result


def timing_window(games, clocks, profile, protocol, *, sensitivity):
    evidence, source_clocks, coverage, exclusions, times = join_games(games, clocks, profile)
    base_pressure, base_thinking = protocol["pressure"][0], protocol["thinking"][0]
    alternatives = [(base_pressure, base_thinking)]
    if sensitivity:
        alternatives += [(p, base_thinking) for p in protocol["pressure"][1:]]
        alternatives += [(base_pressure, t) for t in protocol["thinking"][1:]]
    results = []
    for pressure, thinking in alternatives:
        grouped = band_groups(evidence, pressure, thinking)
        comparisons = {
            left: {metric: measurements(grouped, left, right, metric) for metric in METRICS}
            for left, right in CONTRASTS
        }
        clock_counts = Counter(
            band if band is not None else f"ambiguous_{index}"
            for start, debit, _ in source_clocks
            for index, band in enumerate(clock_bands(start, debit, 600000, 0, pressure, thinking))
        )
        results.append(
            {
                "pressure": pressure,
                "thinking": thinking,
                "counts": {band: len(v) for band, v in grouped.items()},
                "source_clock_counts": clock_counts,
                "comparisons": comparisons,
            }
        )
    grouped = band_groups(evidence, base_pressure, base_thinking)
    phases = {}
    for phase in ("opening", "middlegame", "endgame"):
        subset = {
            band: [(gid, m) for gid, m in units if m["phase"] == phase]
            for band, units in grouped.items()
        }
        phases[phase] = {
            left: {metric: measurements(subset, left, right, metric) for metric in METRICS}
            for left, right in CONTRASTS
        }
    multipv = {
        key: {
            left: {metric: measurements(groups, left, right, metric) for metric in METRICS}
            for left, right in CONTRASTS
        }
        for key, groups in multipv_groups(grouped).items()
    }
    return {
        "coverage": coverage,
        "exclusions": exclusions,
        "mean_debit": times,
        "source_mean_debit_s": mean(x[2] for x in source_clocks) / 1000 if source_clocks else None,
        "comparisons": results,
        "by_phase": phases,
        "multipv": multipv,
        "bootstrap": bootstrap_timing(grouped, games, protocol),
    }


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def run(original, current, clock_manifest):
    if current["snapshot_sha256"] != clock_manifest["snapshot_sha256"]:
        raise ValueError("Game and clock manifests must come from the same snapshot")
    manifest = restore_split(original, current)
    result = evaluate(manifest)
    games_by_id = {g["id"]: g for g in manifest["games"]}
    clock_games = {g["game_id"]: g for g in clock_manifest["games"] if g["is_primary"]}
    result["snapshot_sha256"] = current["snapshot_sha256"]
    result["cohort_changes"] = {key: manifest[key] for key in ("excluded", "new_frame_games")}
    for row in result["results"].values():
        profile = json.dumps(row["profile"], sort_keys=True, separators=(",", ":"))
        row["archived_debit"] = {}
        for cohort in ("development", "holdout"):
            games = [games_by_id[gid] for gid in manifest[cohort]]
            row["archived_debit"][cohort] = timing_window(
                games,
                clock_games,
                profile,
                manifest["protocol"],
                sensitivity=cohort == "development",
            )
        prior = [
            games_by_id[gid]
            for gid in manifest["development"]
            if games_by_id[gid]["date"] >= row["history_dates"][0]
        ]
        row["archived_debit"]["prior"] = timing_window(
            prior,
            clock_games,
            profile,
            manifest["protocol"],
            sensitivity=False,
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "current", "clocks", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    paths = (args.original, args.current, args.clocks)
    result = run(*(json.loads(path.read_text()) for path in paths))
    result["input_sha256"] = [sha(path) for path in paths]
    write_private(args.output, result)


if __name__ == "__main__":
    main()
