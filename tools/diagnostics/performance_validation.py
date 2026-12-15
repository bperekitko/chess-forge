"""Freeze local evidence and evaluate the 09.5.1.2 experiment without engine work."""

import argparse
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path

from .performance_evidence import digest, extract, primary_profile
from .performance_metrics import bootstrap, historical, select_run, split_days, window

PROTOCOL = Path(__file__).with_name("performance_protocol.json")


def primary_frame(g):
    return (
        g["included"]
        and g["setting"] == "online"
        and g["provider"] == "chess_com"
        and g["category"] == "rapid"
        and g["control"] == "600"
        and g["rated"]
        and g["standard"]
        and g["variant"] == "standard"
    )


def available_profiles(games):
    return sorted({key for g in games for key in g["profiles"] if primary_profile(key)})


def freeze(path, protocol):
    games = extract(path)
    cohort = [g for g in games if primary_frame(g)]
    identities = {g["profile"] for g in cohort}
    if len(identities) != 1:
        raise ValueError("This frozen protocol requires exactly one local player")
    development, holdout, cutoff = split_days(cohort)
    with path.open("rb") as source:
        snapshot_hash = hashlib.file_digest(source, "sha256").hexdigest()
    return {
        "protocol": protocol,
        "python": platform.python_version(),
        "snapshot_sha256": snapshot_hash,
        "games": games,
        "profiles": available_profiles(cohort),
        "cutoff": cutoff,
        "development": [g["id"] for g in development],
        "holdout": [g["id"] for g in holdout],
    }


def inventory(games):
    cohorts = Counter()
    statuses = Counter()
    profiles = Counter()
    clock_sources = Counter()
    for g in games:
        cohorts[
            str((g["setting"], g["provider"], g["category"], g["control"], g["rated"], g["color"]))
        ] += 1
        statuses.update(g["run_inventory"])
        profiles.update({digest(key)[:12]: len(v) for key, v in g["profiles"].items()})
        clock_sources[str((g["provider"], *g["raw_clock_metadata"]))] += 1
    return {
        "games": len(games),
        "players": len({g["profile"] for g in games}),
        "included": sum(g["included"] for g in games),
        "sources": sum(g["source_count"] for g in games),
        "dated": sum(bool(g["date"]) for g in games),
        "games_with_completed": sum(bool(g["profiles"]) for g in games),
        "games_with_raw_clocks": sum(g["clock_samples"] > 0 for g in games),
        "clock_samples": sum(g["clock_samples"] for g in games),
        "raw_pgn_clock_tags": sum(g["raw_pgn_clock_tags"] for g in games),
        "clock_provenance_by_provider": Counter(
            f"{g['provider']}/{c.get('clock_provenance', '').rsplit(':', 1)[-1]}"
            for g in games
            for c in g["clocks"]
        ),
        "games_with_results": sum(g["result"] in ("1-0", "0-1", "1/2-1/2") for g in games),
        "games_with_ratings": sum(
            all(rating is not None for rating in g["ratings"]) for g in games
        ),
        "cohorts": cohorts,
        "run_statuses": statuses,
        "completed_by_profile": profiles,
        "raw_clock_metadata": clock_sources,
    }


def selection(games, profile):
    results = Counter()
    for g in games:
        runs = g["profiles"].get(profile, ())
        latest = select_run(runs)
        coverage = select_run(runs, True)
        if latest:
            results["games_with_run"] += 1
            results["games_with_multiple_runs"] += len(runs) > 1
            results["changed"] += latest["id"] != coverage["id"]
            results["extra_pairs"] += sum(m["loss"] is not None for m in coverage["moves"]) - sum(
                m["loss"] is not None for m in latest["moves"]
            )
    return results


def evaluate(manifest):
    p = manifest["protocol"]
    games = manifest["games"]
    # JSON object keys representing position indices are strings on disk.
    for game in games:
        for runs in game["profiles"].values():
            for run in runs:
                run["trace"] = {int(i): v for i, v in run["trace"].items()}
    by_id = {g["id"]: g for g in games}
    dev = [by_id[gid] for gid in manifest["development"]]
    hold = [by_id[gid] for gid in manifest["holdout"]]
    prior, dates = historical(dev + hold, manifest["cutoff"])
    results = {}
    for key in manifest["profiles"]:
        sizes = {}
        for n in p["sample_sizes"]:
            if len(dev) < n:
                sizes[n] = {"available": len(dev), "insufficient": True}
                continue
            sample = dev[-n:]
            w = window(sample, key, p)
            sizes[n] = {
                k: w[k]
                for k in (
                    "population",
                    "games",
                    "eligible",
                    "move_weight",
                    "game_weight",
                    "concentration",
                    "supported",
                )
            }
            sizes[n]["bootstrap"] = bootstrap(sample, key, p)["metrics"]
        d = window(dev, key, p)
        h = window(hold, key, p, sensitivity=False)
        previous = window(prior, key, p, sensitivity=False)
        coverage = window(dev, key, p, coverage=True)
        for report in (d, h, previous, coverage):
            report.pop("anchors")
        results[digest(key)[:12]] = {
            "profile": json.loads(key),
            "development": d,
            "holdout": h,
            "prior": previous,
            "history_dates": dates,
            "selection": selection(dev + hold, key),
            "coverage_development": {
                k: coverage[k]
                for k in (
                    "games",
                    "eligible",
                    "move_weight",
                    "game_weight",
                    "concentration",
                    "opportunities",
                )
            },
            "sample_sizes": sizes,
            "development_ci": bootstrap(dev, key, p),
            "development_session_ci": bootstrap(
                dev, key, p, session_minutes=p["session_gap_minutes"]
            ),
            "holdout_ci": bootstrap(hold, key, p),
            "history_ci": bootstrap(hold, key, p, compare=prior),
            "history_session_ci": bootstrap(
                hold, key, p, compare=prior, session_minutes=p["session_gap_minutes"]
            ),
        }
    return {"inventory": inventory(games), "cohort": inventory(dev + hold), "results": results}


def write_private(path, data):
    with open(path, "x", encoding="utf-8", opener=private_open) as output:
        json.dump(data, output, indent=2, sort_keys=True)
        output.write("\n")


def private_open(path, flags):
    import os

    return os.open(path, flags, 0o600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "evaluate"):
        command = commands.add_parser(name)
        command.add_argument("input", type=Path)
        command.add_argument("output", type=Path)
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL.read_text())
    if args.command == "freeze":
        data = freeze(args.input, protocol)
    else:
        manifest = json.loads(args.input.read_text())
        if manifest["protocol"] != protocol:
            parser.error("Protocol differs from the frozen manifest")
        data = evaluate(manifest)
        with args.input.open("rb") as source:
            data["manifest_sha256"] = hashlib.file_digest(source, "sha256").hexdigest()
    write_private(args.output, data)


if __name__ == "__main__":
    main()
