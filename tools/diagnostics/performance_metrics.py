"""Experimental estimators for the frozen performance validation."""

import math
import random
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, median

from .performance_evidence import SCALE, group_material

MAJOR = {"mistake", "blunder"}


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def interval_bounds(events, known, unknown):
    return [ratio(events, known + unknown), ratio(events + unknown, known + unknown)]


def select_run(runs, coverage=False):
    return max(
        runs,
        key=lambda r: (
            sum(m["loss"] is not None for m in r["moves"]) if coverage else 0,
            r["finished"],
            r["id"],
        ),
        default=None,
    )


def split_days(games):
    days = sorted({game["date"] for game in games if game["date"]})
    if not days:
        return [], [], None
    cutoff = days[-math.ceil(len(days) / 3)]
    dated = sorted((g for g in games if g["date"]), key=lambda g: (g["date"], g["id"]))
    return (
        [g for g in dated if g["date"] < cutoff],
        [g for g in dated if g["date"] >= cutoff],
        cutoff,
    )


def historical(games, cutoff):
    end = max(date.fromisoformat(g["date"]) for g in games if g["date"]) + timedelta(days=1)
    boundary = date.fromisoformat(cutoff)
    previous = boundary - (end - boundary)
    return [g for g in games if g["date"] and previous.isoformat() <= g["date"] < cutoff], [
        previous.isoformat(),
        cutoff,
        end.isoformat(),
    ]


def concentration(loss_counts, cutoff):
    total = sum(value * count for value, count in loss_counts.items())
    if not total:
        return None
    remaining = math.ceil(sum(loss_counts.values()) * cutoff / 100)
    top = 0
    for value, count in sorted(loss_counts.items(), reverse=True):
        included = min(remaining, count)
        top += value * included
        remaining -= included
        if not remaining:
            break
    return top / total


def trigger(moves, predicate):
    for move in moves:
        if move["before"] is None:
            return "unknown", None
        if predicate(move["before"][0]):
            return "triggered", move["ply"]
    return ("no", None) if moves else ("unknown", None)


def first_opening(moves, threshold=200):
    opening = []
    for move in moves:
        if move["phase"] != "opening":
            break
        opening.append(move)
    for move in opening:
        if move["loss"] is None:
            return "unknown", None
        if move["loss"] >= threshold:
            return "event", (move["ply"] + 1) // 2
    return ("no", None) if opening else ("unknown", None)


def recovery(trace, anchor, final_ply, player_plies):
    gap = False
    for index in range(anchor, final_ply + 1):
        after = trace.get(index)
        if after is None:
            gap = True
        elif after[0] >= 1000:
            previous = trace.get(index - 1)
            change = None if previous is None else after[0] - previous[0]
            return (
                "recovered",
                index,
                "player" if index in player_plies else "opponent",
                gap,
                change,
            )
    return ("unknown" if gap else "no"), None, None, gap, None


def source_score(game):
    if game["provider_status"] in ("aborted", "noStart") or not game["color"]:
        return None
    result = game["result"]
    if result == "1/2-1/2":
        return 0.5
    if result in ("1-0", "0-1"):
        return float((result == "1-0") == (game["color"] == "white"))
    return None


def termination(game):
    description = (game["termination"] or "").lower()
    if "on time" in description or game["provider_status"] in ("outoftime", "timeout"):
        return "time"
    if "abandoned" in description:
        return "administrative"
    if any(word in description for word in ("checkmate", "resignation", "drawn", "poddanie")):
        return "other"
    if game["provider_status"] in ("resign", "mate", "draw", "stalemate"):
        return "other"
    return "unknown"


def loss_summary(moves):
    games = defaultdict(list)
    for gid, move in moves:
        if move["loss"] is not None:
            games[gid].append(move["loss"] / SCALE)
    units = sum(map(len, games.values()))
    scores = [value for values in games.values() for value in values]
    labels = [m["label"] for _, m in moves if m["label"] is not None]
    cps = [m["cp"] for _, m in moves if m["cp"] is not None]
    return {
        "games": len(games),
        "eligible": units,
        "move_weight": mean(scores) if scores else None,
        "game_weight": mean(map(mean, games.values())) if games else None,
        "major": [sum(label in MAJOR for label in labels), len(labels)],
        "acpl": [mean(cps) if cps else None, len(cps)],
        "supported": len(games) >= 20 and units >= 100,
    }


def opportunities(moves, before, minimum_loss):
    eligible, missing, misses = Counter(), Counter(), Counter()
    for gid, move in moves:
        if move["before"] and move["before"][0] >= round(SCALE * before):
            if move["loss"] is None:
                missing[gid] += 1
            else:
                eligible[gid] += 1
                misses[gid] += move["loss"] >= round(SCALE * minimum_loss)
    n, u, e = sum(eligible.values()), sum(missing.values()), sum(misses.values())
    pairs = sum(m["loss"] is not None for _, m in moves)
    return {
        "thresholds": [before, minimum_loss],
        "misses": e,
        "known": n,
        "unknown": u,
        "opportunity_games": len(eligible.keys() | missing.keys()),
        "rate": ratio(e, n),
        "game_weight": mean(misses[g] / eligible[g] for g in eligible) if eligible else None,
        "all_pairs_rate": ratio(e, pairs),
        "game_incidence": ratio(sum(v > 0 for v in misses.values()), len(eligible)),
        "bounds": interval_bounds(e, n, u),
    }


def state(expect):
    if expect is None:
        return "unknown"
    if expect <= 400:
        return "low"
    return "high" if expect >= 1600 else "interior"


def verification(moves):
    strata = defaultdict(Counter)
    paired = Counter()
    multipv = defaultdict(list)
    for gid, m in moves:
        if m["loss"] is None:
            continue
        label = "major" if m["label"] in MAJOR else ("other" if m["label"] else "unlabelled")
        resolved = m["same_root"] is not None and m["status"] == "verified"
        selected = bool(m["flags"] or m["status"] in ("verified", "unresolved"))
        for key in (
            "all",
            m["phase"],
            state(m["before"][0]),
            label,
            "/".join([m["phase"], state(m["before"][0]), label]),
        ):
            strata[key].update(
                {
                    "eligible": 1,
                    "selected": int(selected),
                    "resolved": int(resolved),
                    "eligible_pair_linked": int(m["same_root"] is not None),
                    "unresolved": int(m["status"] == "unresolved"),
                    "pending": int(m["status"] == "pending"),
                }
            )
        if resolved:
            verified_major = m["verified_label"] in MAJOR
            if m["label"] is not None and m["verified_label"] is not None:
                paired[f"{label}->{('major' if verified_major else 'other')}"] += 1
            a, b, _, _, mate_before, mate_after = m["same_root"]
            paired["resolved_major"] += verified_major
            if a >= 1300:
                paired["wdl_verified_opportunities"] += 1
                paired["wdl_verified_misses"] += a - b >= 200
            if a >= 1300 or mate_before == m["color"]:
                paired["verified_opportunities"] += 1
                paired["verified_misses"] += a - b >= 200 or (
                    mate_before == m["color"] and mate_after != mate_before
                )
            flags = {
                flag
                for _, provenance, status in m["flags"]
                if status == "verified"
                for flag in provenance.split(",")
            }
            paired["confirmed_defensive_opportunities"] += "defensive_opportunity" in flags
            paired["confirmed_successful_defenses"] += "successful_defense" in flags
            if m["deeper"]:
                c, d, *_ = m["deeper"]
                paired["paired_deeper"] += 1
                paired["deeper_miss_boundary_changes"] += (a - b >= 200) != (c - d >= 200)
                paired["deeper_opportunity_boundary_changes"] += (a >= 1300) != (c >= 1300)
        if m["alternatives"]:
            _, values, depth, width, legal = m["alternatives"]
            best, second = sorted(values, reverse=True)[:2]
            near = sum(best - value <= 60 for value in values)
            multipv[(depth, width, len(values), legal == len(values))].append(
                (gid, near, (len(values) - near) / (len(values) - 1), (best - second) / SCALE)
            )
    return (
        strata,
        paired,
        {
            str(key): {
                "positions": len(items),
                "games": len({x[0] for x in items}),
                "one_near_best": sum(x[1] == 1 for x in items),
                "scarcity": mean(x[2] for x in items),
                "gap": mean(x[3] for x in items),
            }
            for key, items in multipv.items()
        },
    )


def clock_bands(start, elapsed, allocation, increment, pressure, thinking):
    pressure_band = thinking_band = None
    if start is not None and allocation and increment is not None:
        lo, hi = start
        threshold = max(allocation * pressure[0], increment * pressure[1])
        pressure_band = "pressure" if hi <= threshold else "normal" if lo > threshold else None
        if elapsed is not None and lo + increment > 0:
            low = elapsed[0] / (hi + increment)
            high = elapsed[1] / (lo + increment)
            if high <= thinking[0]:
                thinking_band = "rapid"
            elif low >= thinking[1]:
                thinking_band = "prolonged"
            elif low > thinking[0] and high < thinking[1]:
                thinking_band = "intermediate"
    return pressure_band, thinking_band


def reconstructed_interval(start, post, credit, resolution):
    value = start + credit - post
    if value + resolution < 0:
        return None
    return max(0, value - resolution), value + resolution


def band_difference(grouped, left, right, value):
    a, b = grouped.get(left, []), grouped.get(right, [])
    strata = defaultdict(lambda: [[], []])
    for index, units in enumerate((a, b)):
        for gid, m in units:
            val = value(m)
            if val is not None:
                key = (m["phase"], state(m["before"][0]))
                strata[key][index].append((gid, val))
    sums = [0.0, 0.0]
    totals = [0, 0]
    weighted = support = 0
    counts = {}
    common_games = [set(), set()]
    for key, (first, second) in strata.items():
        n, k = len(first), len(second)
        counts[str(key)] = [n, k]
        for index, items in enumerate((first, second)):
            sums[index] += sum(val for _, val in items)
            totals[index] += len(items)
        if n and k:
            support += n + k
            weighted += (n + k) * (mean(x[1] for x in first) - mean(x[1] for x in second))
            common_games[0].update(x[0] for x in first)
            common_games[1].update(x[0] for x in second)
    return {
        "unadjusted": sums[0] / totals[0] - sums[1] / totals[1] if all(totals) else None,
        "adjusted": ratio(weighted, support),
        "totals": totals,
        "strata": counts,
        "common_games": list(map(len, common_games)),
        "dropped_strata": sum(not all(counts) for counts in counts.values()),
    }


def timing(games, runs, protocol):
    coverage = Counter()
    joined = []
    for g, run in zip(games, runs, strict=True):
        by_ply = {m["ply"]: m for m in run["moves"]} if run else {}
        for clock in g["clocks"]:
            valid = clock.get("clock_validity") == "valid"
            coverage["decisions"] += 1
            origin = clock.get("clock_provenance", "").rsplit(":", 1)[-1]
            coverage[origin] += 1
            if not valid:
                continue
            start = clock["clock_before_ms"]
            elapsed = reconstructed_interval(start, clock["clock_after_ms"], g["increment"], 10)
            joined.append((g, (max(0, start - 5), start + 5), elapsed, by_ply.get(clock["ply"])))
    reports = []
    for pressure, thinking in [
        *((p, protocol["thinking"][0]) for p in protocol["pressure"]),
        *((protocol["pressure"][0], t) for t in protocol["thinking"][1:]),
    ]:
        bands = Counter()
        grouped = defaultdict(list)
        for g, start, elapsed, move in joined:
            for band in clock_bands(
                start, elapsed, g["allocation"], g["increment"], pressure, thinking
            ):
                bands[str(band)] += 1
                if move is not None and move["loss"] is not None:
                    grouped[band].append((g["id"], move))
        comparisons = {}
        for left, right in (
            ("pressure", "normal"),
            ("rapid", "intermediate"),
            ("prolonged", "intermediate"),
        ):
            comparisons[left] = {
                "loss": band_difference(grouped, left, right, lambda m: m["loss"] / SCALE),
                "major": band_difference(
                    grouped,
                    left,
                    right,
                    lambda m: int(m["label"] in MAJOR) if m["label"] is not None else None,
                ),
                "multipv_joint": sum(
                    bool(m["alternatives"]) for band in (left, right) for _, m in grouped[band]
                ),
            }
        reports.append(
            {
                "pressure": pressure,
                "thinking": thinking,
                "counts": bands,
                "comparisons": comparisons,
            }
        )
    times = [mean(elapsed) / 1000 for _, _, elapsed, _ in joined if elapsed]
    return coverage, reports, [len(times), mean(times) if times else None]


def window(games, profile, protocol, *, coverage=False, sensitivity=True):
    runs = [select_run(g["profiles"].get(profile, ()), coverage) for g in games]
    moves = [(g["id"], m) for g, run in zip(games, runs, strict=True) if run for m in run["moves"]]
    result = loss_summary(moves)
    result["population"] = len(games)
    result["selected_runs"] = sum(r is not None for r in runs)
    result["source_decisions"] = sum(len(g["clocks"]) for g in games)
    result["selected_decisions"] = len(moves)
    result["colors"] = {
        color: [
            sum(g["color"] == color for g in games),
            sum(g["color"] == color and r is not None for g, r in zip(games, runs, strict=True)),
        ]
        for color in ("white", "black")
    }
    result["missing_pairs"] = len(moves) - result["eligible"]
    result["zero_loss"] = sum(m["loss"] == 0 for _, m in moves)
    result["concentration"] = {
        p: concentration(Counter(m["loss"] for _, m in moves if m["loss"] is not None), p)
        for p in (protocol["concentration"] if sensitivity else [10])
    }
    result["opportunities"] = [
        opportunities(moves, before, minimum_loss)
        for before, minimum_loss in [
            protocol["opportunity_base"],
            *(protocol["opportunity_variants"] if sensitivity else []),
        ]
    ]
    phases, exact, grouped = defaultdict(list), defaultdict(list), defaultdict(list)
    for gid, move in moves:
        phases[move["phase"]].append((gid, move))
        if move["phase"] == "endgame":
            exact[str(move["material"])].append((gid, move))
            grouped[str(group_material(move["material"]))].append((gid, move))
    for name, strata in (("phases", phases), ("exact", exact), ("grouped", grouped)):
        result[name] = {k: loss_summary(v) for k, v in strata.items()}
    result["verification"], result["paired"], result["multipv"] = verification(moves)
    result["timing"] = timing(
        games,
        runs,
        protocol
        if sensitivity
        else {
            **protocol,
            "pressure": protocol["pressure"][:1],
            "thinking": protocol["thinking"][:1],
        },
    )
    episodes, opening, competition, sources = Counter(), Counter(), Counter(), Counter()
    anchors = {}
    first, checkpoints, paired_snapshots, rating_gaps = [], defaultdict(list), [], defaultdict(list)
    dated_ratings = defaultdict(list)
    for g, run in zip(games, runs, strict=True):
        score = source_score(g)
        term = termination(g)
        competition[str(score)] += 1
        competition[f"termination_{term}"] += 1
        competition["time_forfeit_loss"] += term == "time" and score == 0
        competition["known_termination_result"] += term != "unknown" and score is not None
        player_index = int(g["color"] == "black")
        player, opponent = g["ratings"][player_index], g["ratings"][1 - player_index]
        if g["rated"] and player is not None and opponent is not None:
            sources["rated_with_ratings"] += 1
            sources["both_raw_ratings_match"] += g["rated"] and g["ratings"] == g["raw_ratings"]
            sources["both_headers_match"] += all(g["rating_header_match"])
            if score is not None:
                diff = opponent - player
                rating_gaps["below" if diff < -100 else "above" if diff > 100 else "even"].append(
                    (score, diff)
                )
            if g["date"]:
                dated_ratings[g["date"]].append((g["start"], player))
        own = run["moves"] if run else []
        trace = run["trace"] if run else {}
        shape, event = first_opening(own) if g["standard"] else ("setup", None)
        opening[shape] += 1
        if event is not None:
            first.append(event)
        if g["standard"]:
            for index in (20, 30):
                if index in trace:
                    checkpoints[index].append(trace[index][0] / SCALE)
                else:
                    opening[f"{index}_{'early' if g['plies'] < index else 'missing'}"] += 1
            if 20 in trace and 30 in trace:
                paired_snapshots.append((trace[30][0] - trace[20][0]) / SCALE)
        for name, predicate in (
            ("conversion", lambda b: b >= 1600),
            ("recovery", lambda b: b <= 400),
        ):
            status, ply = trigger(own, predicate)
            episodes[f"{name}_{status}"] += 1
            if ply is None:
                continue
            anchors.setdefault(g["id"], {})[name] = [ply, trace[ply - 1][1]]
            if name == "conversion":
                episodes[f"conversion_result_{score}"] += 1
                episodes[f"conversion_termination_{term}_{score}"] += 1
            else:
                label, where, actor, gap, change = recovery(
                    trace,
                    ply,
                    g["plies"],
                    {m["ply"] for m in own},
                )
                episodes[f"recovery_outcome_{label}"] += 1
                episodes[f"recovery_result_{score}"] += 1
                if where is not None:
                    episodes[f"recovery_crossing_{actor}"] += 1
                    episodes["recovery_crossing_with_gap"] += gap
                    episodes["recovery_opponent_swing_at_least_10pp"] += (
                        actor == "opponent" and change is not None and change >= 200
                    )
                    anchors[g["id"]][name] += [where, trace[where][1], actor, gap, change]
    for name, successes, known, unknown in (
        (
            "conversion",
            episodes["conversion_result_1.0"],
            sum(episodes[f"conversion_result_{s}"] for s in (0.0, 0.5, 1.0)),
            episodes["conversion_result_None"],
        ),
        (
            "recovery",
            episodes["recovery_outcome_recovered"],
            sum(episodes[f"recovery_outcome_{s}"] for s in ("recovered", "no")),
            episodes["recovery_outcome_unknown"],
        ),
    ):
        result[f"{name}_bounds"] = interval_bounds(successes, known, unknown)
    result["episodes"] = episodes
    result["opening"] = {
        "counts": opening,
        "first_median": median(first) if first else None,
        "snapshots": {i: [len(v), mean(v)] for i, v in checkpoints.items()},
        "paired": [len(paired_snapshots), mean(paired_snapshots) if paired_snapshots else None],
    }
    result["competition"] = competition
    result["source_audit"] = sources
    result["rating_gaps"] = {
        k: [len(v), mean(x[0] for x in v), mean(x[1] for x in v)] for k, v in rating_gaps.items()
    }
    result["rating_endpoint_change"] = None
    days = sorted(dated_ratings)
    if days:
        endpoints = [dated_ratings[days[0]], dated_ratings[days[-1]]]
        ordered = all(
            len(x) == 1 or (all(t is not None for t, _ in x) and len({t for t, _ in x}) == len(x))
            for x in endpoints
        )
        if ordered and (len(days) > 1 or len(endpoints[0]) > 1):
            result["rating_endpoint_change"] = max(endpoints[1])[1] - min(endpoints[0])[1]
    result["anchors"] = anchors
    return result


def percentile(values, p):
    index = (len(values) - 1) * p
    lo = math.floor(index)
    return values[lo] + (values[math.ceil(index)] - values[lo]) * (index - lo)


def sample_stats(groups, protocol):
    counts = Counter()
    summary = Counter()
    first_events = []
    for loss_counts, fields, first_event in groups:
        counts.update(loss_counts)
        summary.update(fields)
        if first_event is not None:
            first_events.append(first_event)
    known = sum(counts.values())
    return {
        "loss": ratio(sum(k * v for k, v in counts.items()), known * SCALE),
        "game_weight": ratio(summary["game_loss"], summary["loss_games"]),
        "major": ratio(summary["major"], summary["classified"]),
        "miss": ratio(summary["misses"], summary["opportunities"]),
        "result": ratio(summary["points"], summary["results"]),
        "conversion": ratio(summary["converted"], summary["conversion_known"]),
        "recovery": ratio(summary["recovered"], summary["recovery_known"]),
        "opening_first_median": median(first_events) if first_events else None,
        "opening_checkpoint_difference": ratio(summary["snapshot_delta"], summary["snapshots"]),
        **{f"top{p}": concentration(counts, p) for p in protocol["concentration"]},
    }


def clusters(games, profile, protocol, session_minutes=None):
    clusters = []
    previous_end = None
    for g in sorted(games, key=lambda g: (g["date"] or "", g["start"] or 0, g["id"])):
        run = select_run(g["profiles"].get(profile, ()))
        moves = run["moves"] if run else []
        counts = Counter(m["loss"] for m in moves if m["loss"] is not None)
        opps = opportunities([(g["id"], m) for m in moves], *protocol["opportunity_base"])
        value = source_score(g)
        trace = run["trace"] if run else {}
        _, conversion_ply = trigger(moves, lambda b: b >= 1600)
        _, recovery_ply = trigger(moves, lambda b: b <= 400)
        recovery_status = None
        if recovery_ply is not None:
            recovery_status = recovery(trace, recovery_ply, g["plies"], ())[0]
        _, first_event = first_opening(moves) if g["standard"] else (None, None)
        snapshots = g["standard"] and 20 in trace and 30 in trace
        fields = {
            "game_loss": ratio(sum(k * v for k, v in counts.items()), sum(counts.values()) * SCALE)
            or 0,
            "loss_games": int(bool(counts)),
            "major": sum(m["label"] in MAJOR for m in moves),
            "classified": sum(m["label"] is not None for m in moves),
            "misses": opps["misses"],
            "opportunities": opps["known"],
            "points": value or 0,
            "results": int(value is not None),
            "converted": int(conversion_ply is not None and value == 1),
            "conversion_known": int(conversion_ply is not None and value is not None),
            "recovered": int(recovery_status == "recovered"),
            "recovery_known": int(recovery_status in ("no", "recovered")),
            "snapshot_delta": (trace[30][0] - trace[20][0]) / SCALE if snapshots else 0,
            "snapshots": int(snapshots),
        }
        if (
            session_minutes is None
            or previous_end is None
            or g["start"] is None
            or not 0 <= g["start"] - previous_end <= session_minutes * 60_000
        ):
            clusters.append([])
        clusters[-1].append((counts, fields, first_event))
        previous_end = g["end"]
    return clusters


def bootstrap(games, profile, protocol, *, compare=None, session_minutes=None):
    rng = random.Random(protocol["bootstrap_seed"])
    current = clusters(games, profile, protocol, session_minutes)
    previous = (
        clusters(compare, profile, protocol, session_minutes) if compare is not None else None
    )
    results = defaultdict(list)
    samples = protocol["bootstrap_replicates"]

    def draw(blocks):
        return sample_stats(
            (item for block in rng.choices(blocks, k=len(blocks)) for item in block),
            protocol,
        )

    for _ in range(samples):
        a = draw(current)
        b = draw(previous) if previous is not None else {key: 0 for key in a}
        for key, value in a.items():
            if value is not None and b[key] is not None:
                results[key].append(value - b[key])
    output = {}
    for key in sample_stats([], protocol):
        values = sorted(results[key])
        bounds = (
            [percentile(values, p) for p in (0.025, 0.975)]
            if (len(values) >= math.ceil(samples * 0.95))
            else None
        )
        output[key] = {
            "defined": len(values),
            "interval": bounds,
            "degenerate": bounds is not None and bounds[0] == bounds[1],
        }
    return {
        "blocks": len(current),
        "prior_blocks": len(previous) if previous is not None else None,
        "metrics": output,
    }
