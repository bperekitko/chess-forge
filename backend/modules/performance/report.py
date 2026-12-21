"""Aggregate eligible units and keep the game as the resampling unit."""

import math
import platform
import random
from collections import Counter
from dataclasses import dataclass, field
from heapq import nsmallest
from statistics import median
from typing import Any
from uuid import UUID

from backend.modules.performance.corpus import PerformanceFilters, has_rated_pool, identifier
from backend.modules.performance.evidence import SCALE
from backend.modules.performance.phases import (
    collect_opening,
    collect_quality,
    historical_metrics,
    opening_evidence,
    position_state,
    quality_strata,
)
from backend.modules.performance.phases import window_report as phase_window_report
from backend.modules.performance.statistics import (
    ADVANTAGE,
    DISADVANTAGE,
    MAJOR,
    SESSION_MINUTES,
    bootstrap_interval,
    concentration,
    interval_bounds,
    missed_opportunity,
    ratio,
    recovery,
    session_blocks,
    source_score,
    termination,
    time_forfeit,
    trigger,
    verified_opportunity,
)
from backend.modules.performance.time_analytics import (
    TIME_MEANS,
    collect_clock,
    historical_clock_metrics,
    window_clock_report,
)

VERSION = "09.5.4-v1"
SEED = 9512
REPLICATES = 2000
GAME_FLOOR = 20
MOVE_FLOOR = 100
CONCENTRATION = 10
MOVE_METRICS = (
    "loss",
    "game_weighted_loss",
    "acpl",
    "preliminary_major",
    "verified_major",
    "concentration",
    "missed",
    "verified_missed",
)
GAME_METRICS = (
    "converted",
    "converted_excluding_endings",
    "recovered",
    "recovered_excluding_endings",
    "recovery_nonloss",
    "recovery_nonloss_excluding_endings",
    "score",
    "win",
    "draw",
    "loss_result",
    "time_forfeit",
)


@dataclass
class GameSample:
    game: dict[str, Any]
    units: dict[str, tuple[float, int]] = field(default_factory=dict)
    losses: Counter[int] = field(default_factory=Counter)
    unknown: Counter[str] = field(default_factory=Counter)
    coverage: Counter[str] = field(default_factory=Counter)
    episodes: dict[str, Any] = field(default_factory=dict)
    moves: list[dict[str, Any]] = field(default_factory=list)
    opening: dict[str, Any] = field(default_factory=dict)
    phase_coverage: dict[str, Counter[str]] = field(default_factory=dict)
    rating: int | None = None
    gap: int | None = None
    band: str | None = None
    time_forfeit_loser: str | None = None
    loss_plies: list[tuple[int, int]] = field(default_factory=list)
    timing: dict[str, Any] | None = None
    coaching_observations: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def add(self, metric: str, value: float) -> None:
        total, count = self.units.get(metric, (0.0, 0))
        self.units[metric] = (total + value, count + 1)


def outcome_metrics(sample: GameSample, rated_pool: bool) -> tuple[float | None, str]:
    game = sample.game
    score = source_score(game)
    ending = termination(game)
    if score is not None:
        sample.add("score", score)
        for key, value in (("win", 1.0), ("draw", 0.5), ("loss_result", 0.0)):
            sample.add(key, float(score == value))
        timed_loss, sample.time_forfeit_loser = time_forfeit(game, ending)
        if timed_loss is None:
            sample.unknown["time_forfeit"] += 1
            if ending == "time":
                sample.coverage["time_forfeit_unconfirmed"] += 1
        else:
            sample.add("time_forfeit", float(timed_loss))
        sample.coverage[f"termination_{ending}"] += 1
    else:
        sample.unknown["score"] += 1
    if rated_pool:
        player = int(game["color"] == "black")
        sample.rating, opponent = game["ratings"][player], game["ratings"][1 - player]
        sample.coverage["unknown_opponent_gap"] += sample.rating is None or opponent is None
        if sample.rating is not None and opponent is not None:
            sample.gap = opponent - sample.rating
            sample.band = "below" if sample.gap < -100 else "above" if sample.gap > 100 else "even"
            if score is not None:
                sample.add(f"score_gap_{sample.band}", score)
                sample.add(f"score_color_{game['color']}_gap_{sample.band}", score)
    if score is not None:
        sample.add(f"score_color_{game['color']}", score)
    return score, ending


def move_metrics(
    sample: GameSample,
    move: dict[str, Any],
    include_evidence: bool,
    verification_tiers: dict[str, Any],
    *,
    collect_loss_plies: bool = True,
) -> None:
    metrics: list[str] = []
    loss, before, same_root = move["loss"], move["before"], move["same_root"]
    label = move["label"]
    if loss is not None:
        sample.losses[loss] += 1
        if collect_loss_plies:
            sample.loss_plies.append((loss, move["ply"]))
        sample.add("loss", loss)
        metrics.extend(("loss", "game_weighted_loss", "concentration"))
        if move["cp"] is not None:
            sample.add("acpl", move["cp"])
            metrics.append("acpl")
        if label is not None:
            sample.add("preliminary_major", float(label in MAJOR))
            metrics.append("preliminary_major")
        else:
            sample.coverage["unlabelled_pairs"] += 1
    else:
        sample.coverage["missing_pairs"] += 1
    opportunity, missed = missed_opportunity(before[0] if before else None, loss)
    if opportunity:
        if missed is None:
            sample.unknown["missed"] += 1
            metrics.append("missed_unknown_outcome")
        else:
            sample.add("missed", float(missed))
            metrics.append("missed")
    elif before is None:
        sample.coverage["unknown_opportunity_eligibility"] += 1

    selected = bool(move["flags"] or move["status"] in ("verified", "unresolved"))
    resolved = same_root is not None and move["status"] == "verified"
    sample.coverage["verification_selected"] += selected
    sample.coverage["verification_resolved"] += resolved
    sample.coverage["verification_unresolved"] += selected and not resolved
    sample.coverage["verification_pending"] += move["status"] == "pending"
    if resolved:
        verified = move["verified_label"]
        tier = move["verification_tier"]
        tier_id = identifier(tier)
        verification_tiers[tier_id] = tier
        major_key = f"verified_major:{tier_id}"
        missed_key = f"verified_missed:{tier_id}"
        if verified is not None:
            sample.add(major_key, float(verified in MAJOR))
            metrics.append(major_key)
        qualifies, missed = verified_opportunity(same_root, move["color"])
        if qualifies:
            sample.add(missed_key, float(missed))
            metrics.append(missed_key)
    if include_evidence:
        sample.moves.append(
            {
                **{
                    key: move[key]
                    for key in (
                        "ply",
                        "before",
                        "after",
                        "loss",
                        "cp",
                        "label",
                        "status",
                        "verified_label",
                        "verification_reason",
                        "verification_attempt_evidence",
                        "same_root",
                        "flags",
                    )
                },
                "metrics": metrics,
                "phase": move["phase"],
                "position_state": position_state(before),
                "endgame_material": move["material"],
                "phase_strata": quality_strata(move),
                "standard_exclusion": (
                    None
                    if loss is not None
                    else "missing_before"
                    if before is None
                    else "missing_after"
                    if move["after"] is None
                    else "incompatible_pair"
                ),
            }
        )


def episode_metrics(sample: GameSample, score: float | None, ending: str) -> None:
    run = sample.game["run"]
    moves = run["moves"] if run else []
    trace = run["trace"] if run else {}
    for kind, metric, predicate in (
        ("conversion", "converted", lambda b: b >= ADVANTAGE),
        ("recovery", "recovered", lambda b: b <= DISADVANTAGE),
    ):
        status, ply = trigger(moves, predicate)
        episode: dict[str, Any] = {"eligibility": status, "first_ply": ply}
        sample.episodes[kind] = episode
        sample.coverage[f"{kind}_{status}"] += 1
        if ply is None:
            continue
        episode["before"] = trace[ply - 1]
        episode["score"] = score
        episode["termination"] = ending
        result = (
            {1.0: "win", 0.5: "draw", 0.0: "loss"}.get(score, "unknown")
            if score is not None
            else "unknown"
        )
        sample.coverage[f"{kind}_result_{result}"] += 1
        ordinary_ending = ending not in ("administrative", "time")
        if kind == "conversion":
            episode["outcome"] = result
            if score is None:
                sample.unknown[metric] += 1
            else:
                sample.add(metric, float(score == 1))
                if ordinary_ending:
                    sample.add("converted_excluding_endings", float(score == 1))
        else:
            outcome, where, actor, gap, change = recovery(
                trace, ply, run["plies"], {move["ply"] for move in moves}
            )
            episode.update(
                outcome=outcome,
                crossing_ply=where,
                crossing=trace.get(where),
                actor=actor,
                earlier_gap=gap,
                crossing_gain_units=change,
            )
            if score is not None:
                sample.add("recovery_nonloss", float(score >= 0.5))
                if ordinary_ending:
                    sample.add("recovery_nonloss_excluding_endings", float(score >= 0.5))
            else:
                sample.unknown["recovery_nonloss"] += 1
            if outcome == "unknown":
                sample.unknown[metric] += 1
            else:
                sample.add(metric, float(outcome == "recovered"))
                if ordinary_ending:
                    sample.add("recovered_excluding_endings", float(outcome == "recovered"))


def sample_game(
    game: dict[str, Any],
    rated_pool: bool,
    include_evidence: bool,
    verification_tiers: dict[str, Any],
    *,
    coaching: bool = False,
) -> GameSample:
    sample = GameSample(game)
    score, ending = outcome_metrics(sample, rated_pool)
    run = game["run"]
    if game["source_decisions"] is None:
        sample.coverage["unknown_source_decision_games"] += 1
    else:
        sample.coverage["source_decisions"] += game["source_decisions"]
    sample.coverage["selected_decisions"] += len(run["moves"]) if run else 0
    for move in run["moves"] if run else ():
        move_metrics(
            sample, move, include_evidence, verification_tiers, collect_loss_plies=not coaching
        )
    if sample.losses:
        total, count = sample.units["loss"]
        sample.units["game_weighted_loss"] = (total / count, 1)
        sample.units["concentration"] = (total, count)
    sample.opening = opening_evidence(game)
    collect_opening(sample.opening, sample.add)
    sample.phase_coverage = collect_quality(
        run["moves"] if run else [],
        game["source_decisions"],
        sample.add,
        include_exact_material=not coaching,
    )
    sample.timing = collect_clock(
        game, sample.add, include_evidence, identifier, include_associations=not coaching
    )
    episode_metrics(sample, score, ending)
    return sample


def metrics_for(names: tuple[str, ...]) -> tuple[str, ...]:
    return names + tuple(
        f"score{color}{band}"
        for color in ("", "_white", "_black")
        for band in ("", "_gap_below", "_gap_even", "_gap_above")
        if color or band
    )


def metric_value(name: str, n: float, d: int) -> float | None:
    metric = name.rsplit(":", 1)[-1]
    if name.startswith("time:") and metric in TIME_MEANS:
        return ratio(n, d)
    divisor = (
        SCALE
        if metric in ("loss", "game_weighted_loss") or metric.startswith("snapshot_")
        else 100
        if metric == "acpl"
        else 1
    )
    value = ratio(n, d)
    return value * 100 / divisor if value is not None else None


def bootstrap(
    current: list[GameSample],
    previous: list[GameSample] | None,
    names: tuple[str, ...],
    *,
    session: bool = False,
) -> dict[str, Any]:
    rng = random.Random(SEED)
    median_index = names.index("first_error_median") if "first_error_median" in names else None
    values: dict[str, list[float]] = {name: [] for name in names}

    def encode(
        samples: list[GameSample],
    ) -> list[tuple[list[tuple[int, float, int]], Counter[int], list[float]]]:
        blocks = []
        for block in session_blocks(
            samples, lambda item: item.game, SESSION_MINUTES if session else None
        ):
            totals: dict[int, float] = {}
            counts: Counter[int] = Counter()
            losses: Counter[int] = Counter()
            opening_moves: list[float] = []
            for item in block:
                for index, name in enumerate(names):
                    total, count = item.units.get(name, (0.0, 0))
                    if count and index == median_index:
                        opening_moves.append(total)
                    elif count:
                        totals[index] = totals.get(index, 0) + total
                        counts[index] += count
                if "concentration" in names:
                    losses.update(item.losses)
            blocks.append(([(i, totals[i], d) for i, d in counts.items()], losses, opening_moves))
        return blocks

    concentration_index = names.index("concentration") if "concentration" in names else None

    def draw(
        blocks: list[tuple[list[tuple[int, float, int]], Counter[int], list[float]]],
    ) -> list[float | None]:
        totals = [0.0] * len(names)
        counts = [0] * len(names)
        histogram = [0] * (SCALE + 1) if concentration_index is not None else []
        opening_moves: list[float] = []
        for index, weight in Counter(rng.choices(range(len(blocks)), k=len(blocks))).items():
            fields, losses, events = blocks[index]
            opening_moves.extend(events * weight)
            for i, total, count in fields:
                totals[i] += total * weight
                counts[i] += count * weight
            for loss, count in losses.items():
                histogram[loss] += count * weight
        estimates = [
            metric_value(name, n, d) for name, n, d in zip(names, totals, counts, strict=True)
        ]
        if median_index is not None:
            estimates[median_index] = median(opening_moves) if opening_moves else None
        if concentration_index is not None:
            total = totals[concentration_index]
            estimate = None
            if total:
                remaining = math.ceil(counts[concentration_index] * CONCENTRATION / 100)
                top = 0
                for loss in descending_losses:
                    take = min(remaining, histogram[loss])
                    top += loss * take
                    remaining -= take
                    if not remaining:
                        break
                estimate = top / total * 100
            estimates[concentration_index] = estimate
        return estimates

    if not names:
        return {}
    first = encode(current)
    second = encode(previous) if previous is not None else None
    descending_losses = sorted(
        {loss for _, histogram, _ in first for loss in histogram}
        | {loss for _, histogram, _ in second or () for loss in histogram},
        reverse=True,
    )
    for _ in range(REPLICATES):
        a = draw(first)
        b = draw(second) if second is not None else [0.0] * len(names)
        for name, x, y in zip(names, a, b, strict=True):
            if x is not None and y is not None:
                values[name].append(x - y)
    return {name: bootstrap_interval(draws, REPLICATES) for name, draws in values.items()}


def rating_summary(samples: list[GameSample], *, coaching: bool = False) -> dict[str, Any]:
    observations = []
    seen = set()
    for sample in sorted(
        samples, key=lambda x: (x.game["date"] or "", x.game["start"] or 0, x.game["id"])
    ):
        game = sample.game
        if sample.rating is None or game["date"] is None:
            continue
        record = game["recorded_id"] or game["source"]
        if record in seen:
            continue
        seen.add(record)
        observations.append(
            {
                "game_id": game["id"],
                "source_id": game["source"],
                "date": game["date"],
                "started_at_ms": game["start"],
                "rating": sample.rating,
            }
        )
    endpoints = None
    change = None
    if len(observations) >= 2:
        first, last = observations[0], observations[-1]
        if all(
            len(items) == 1 or (all(t is not None for t in items) and len(set(items)) == len(items))
            for point in (first, last)
            if (items := [x["started_at_ms"] for x in observations if x["date"] == point["date"]])
        ):
            endpoints = [first, last]
            change = last["rating"] - first["rating"]
    return {
        **(
            {"observations": observations}
            if not coaching
            else {"observation_count": len(observations)}
        ),
        "endpoints": endpoints
        if not coaching or endpoints is None
        else [{"date": point["date"], "rating": point["rating"]} for point in endpoints],
        "delta": change,
        "missing_rating": sum(x.rating is None for x in samples),
        "undated_rating": sum(x.rating is not None and x.game["date"] is None for x in samples),
    }


def window_report(
    samples: list[GameSample],
    evidence_game: str | None,
    verification_tiers: dict[str, Any],
    *,
    dashboard: bool = False,
    coaching: bool = False,
) -> dict[str, Any]:
    tier_metrics = tuple(
        f"{name}:{tier}"
        for tier in sorted(verification_tiers)
        for name in ("verified_major", "verified_missed")
    )
    names = metrics_for(
        tuple(name for name in MOVE_METRICS if name not in ("verified_major", "verified_missed"))
        + tier_metrics
        + GAME_METRICS
    )
    histogram: Counter[int] = Counter()
    coverage: Counter[str] = Counter()
    unknown: Counter[str] = Counter()
    for sample in samples:
        histogram.update(sample.losses)
        coverage.update(sample.coverage)
        unknown.update(sample.unknown)
        if reason := sample.game["analysis_exclusion"]:
            coverage[reason] += 1
    metrics: dict[str, Any] = {}
    for name in names:
        contributors = [sample for sample in samples if name in sample.units]
        total = sum(x.units[name][0] for x in contributors)
        denominator = sum(x.units[name][1] for x in contributors)
        pairs = sum(x.units.get("loss", (0, 0))[1] for x in contributors)
        move_level = name.split(":")[0] in MOVE_METRICS
        supported = len(contributors) >= GAME_FLOOR and (
            not move_level or (pairs if name == "game_weighted_loss" else denominator) >= MOVE_FLOOR
        )
        value = metric_value(name, total, denominator)
        if name == "concentration":
            share = concentration(histogram, CONCENTRATION)
            value = None if share is None else share * 100
            total = 0 if share is None else round(total * share)
        metrics[name] = {
            "value": value,
            "numerator": total,
            "denominator": denominator,
            "games": len(contributors),
            "supported": supported,
            "unknown_outcomes": unknown[name],
            "no_observed_variation": bool(denominator)
            and (
                name not in ("loss", "game_weighted_loss", "acpl", "concentration")
                and (total == 0 or total == denominator)
            ),
        }
        if name == "concentration":
            metrics[name]["top_moves"] = math.ceil(denominator * CONCENTRATION / 100)
            metrics[name]["total_loss_units"] = sum(k * v for k, v in histogram.items())
            metrics[name]["no_observed_loss"] = share is None and bool(denominator)
        if name in ("missed", "converted", "recovered", "recovery_nonloss"):
            metrics[name]["observable_bounds"] = [
                x * 100 if x is not None else None
                for x in interval_bounds(int(total), denominator, unknown[name])
            ]
    intervals = (
        bootstrap(
            samples,
            None,
            tuple(name for name, m in metrics.items() if m["supported"] and m["value"] is not None),
        )
        if not coaching
        else {}
    )
    for name, metric in metrics.items():
        metric["uncertainty"] = intervals.get(name)
    timing = window_clock_report(
        samples,
        None if coaching else bootstrap,
        GAME_FLOOR,
        MOVE_FLOOR,
        SEED,
        REPLICATES,
        include_associations=not coaching,
    )
    result = {
        "population": len(samples),
        "analyzed_games": sum(x.game["run"] is not None for x in samples),
        "coverage": dict(coverage),
        "metrics": metrics,
        "rating": rating_summary(samples, coaching=coaching),
        "phase_analytics": phase_window_report(
            samples,
            None if coaching else bootstrap,
            metric_value,
            GAME_FLOOR,
            MOVE_FLOOR,
            coaching=coaching,
        ),
        "time_analytics": timing,
    }
    if coaching:
        return result
    ranked = nsmallest(
        metrics["concentration"]["top_moves"],
        ((-loss, sample.game["id"], ply) for sample in samples for loss, ply in sample.loss_plies),
    )
    top_boundary = ranked[-1] if ranked else None
    top_ranks: dict[str, int] = {}
    for index, (_, game_id, _) in enumerate(ranked):
        top_ranks.setdefault(game_id, index + 1)
    common_clock = {
        (row["phase"], row["before_state"], "")
        for row in timing["rapid_vs_intermediate"]["overall"]["loss"]["strata"]
        if row["common"]
    }
    games = []
    for sample in samples:
        game = sample.game
        run = game["run"]
        entry = {
            **{
                k: game[k]
                for k in (
                    "id",
                    "fingerprint",
                    "source",
                    "date",
                    "color",
                    "result",
                    "termination",
                    "analysis_exclusion",
                )
            },
            "run_id": run["id"] if run else None,
            "time_forfeit_loser": sample.time_forfeit_loser,
            "contributions": {
                k: v
                for k, v in sample.units.items()
                if not k.startswith(("phase:", "snapshot_", "first_error_"))
            },
            "time_coverage": (
                {key: sample.timing[key] for key in ("coverage", "exclusions", "exclusion_flags")}
                if sample.timing is not None
                else None
            ),
            "phase_opening": sample.opening,
            "phase_missing_replay_decisions": sample.phase_coverage.get("unknown", Counter()).get(
                "missing_replay", 0
            ),
            "unknown_outcomes": dict(sample.unknown),
            "coverage": dict(sample.coverage),
            "episodes": sample.episodes,
            "rating": sample.rating,
            "opponent_gap": sample.gap,
            "opponent_band": sample.band,
        }
        if dashboard:
            entry.update(
                white_name=game["white_name"],
                black_name=game["black_name"],
                top_loss_rank=top_ranks.get(game["id"])
                if metrics["concentration"]["value"] is not None
                else None,
            )
            for key, contribution in sample.units.items():
                if key == "phase:endgame:loss" or key.startswith(("snapshot_", "first_error_")):
                    entry["contributions"][key] = contribution
            if sample.timing is not None:
                rows = sample.timing["cells"].get(("overall", "loss"), {})
                entry["clock_contrast_decisions"] = sum(
                    n for (stratum, _), (_, n) in rows.items() if stratum in common_clock
                )
        if game["id"] == evidence_game:
            entry["evidence"] = render_evidence(sample, top_boundary)
        games.append(entry)
    return {**result, "concentration_boundary": top_boundary, "games": games}


def difference_report(
    current: list[GameSample],
    previous: list[GameSample],
    a: dict[str, Any],
    b: dict[str, Any],
    comparable_metadata: bool,
) -> dict[str, Any]:
    current_metrics = (
        a["metrics"] | historical_metrics(a.get("phase_analytics")) | historical_clock_metrics(a)
    )
    prior_metrics = (
        b["metrics"] | historical_metrics(b.get("phase_analytics")) | historical_clock_metrics(b)
    )
    names = tuple(
        name
        for name, metric in current_metrics.items()
        if comparable_metadata
        and metric["supported"]
        and prior_metrics[name]["supported"]
        and metric["value"] is not None
        and prior_metrics[name]["value"] is not None
    )
    intervals = bootstrap(current, previous, names)
    sessions = bootstrap(current, previous, names, session=True)

    def mix(samples: list[GameSample]) -> dict[str, Any]:
        return {
            "color": dict(Counter(x.game["color"] for x in samples)),
            "opponent_band": dict(Counter(x.band or "unknown" for x in samples)),
            "mean_opponent_gap": ratio(
                sum(x.gap or 0 for x in samples), sum(x.gap is not None for x in samples)
            ),
            "analyzed_games": sum(x.game["run"] is not None for x in samples),
            "population": len(samples),
        }

    mix_a, mix_b = mix(current), mix(previous)

    # A directional label requires stability across resampling units and comparable observed mix.
    def fractions(mix: dict[str, Any], key: str) -> dict[str, float | None]:
        return {k: ratio(n, mix["population"]) for k, n in mix[key].items()}

    composition_changed = any(
        fractions(mix_a, key) != fractions(mix_b, key) for key in ("color", "opponent_band")
    )
    for name, metric in current_metrics.items():
        other = prior_metrics[name]
        value, prior = metric["value"], other["value"]
        delta = value - prior if value is not None and prior is not None else None
        game_ci = intervals.get(name)
        session_ci = sessions.get(name)
        direction = None
        status = "insufficient_support" if comparable_metadata else "unknown_metadata"
        if game_ci and session_ci:
            status = "uncertain_direction"
            game_bounds, session_bounds = game_ci["interval"], session_ci["interval"]
            if (
                game_bounds
                and session_bounds
                and not game_ci["degenerate"]
                and not session_ci["degenerate"]
            ):
                if min(game_bounds[0], session_bounds[0]) > 0:
                    direction = "increase"
                elif max(game_bounds[1], session_bounds[1]) < 0:
                    direction = "decrease"
            coverage_changed = ratio(metric["games"], len(current)) != ratio(
                other["games"], len(previous)
            )
            if composition_changed or coverage_changed:
                status = "review_composition_or_coverage"
                direction = None
            elif direction is not None:
                status = "supported_direction"
        metric["comparison"] = {
            "delta": delta,
            "status": status,
            "direction": direction,
            "game_uncertainty": game_ci,
            "session_uncertainty": session_ci,
        }
    rating_a, rating_b = a["rating"]["delta"], b["rating"]["delta"]
    return {
        "current_mix": mix_a,
        "prior_mix": mix_b,
        "comparable_metadata": comparable_metadata,
        "rating_delta_difference": rating_a - rating_b
        if (comparable_metadata and rating_a is not None and rating_b is not None)
        else None,
    }


def source_results(
    records: list[dict[str, Any]], cohorts: dict[str, Any], window: str, *, coaching: bool = False
) -> dict[str, Any]:
    """Describe source outcomes across the selected population, with separate rating histories."""
    samples = []
    rating_groups: dict[str, list[GameSample]] = {}
    games = []
    for game in records:
        if game["window"] != window:
            continue
        sample = GameSample(game)
        cohort = game["cohort"]
        outcome_metrics(sample, has_rated_pool(cohorts[cohort]["dimensions"]))
        samples.append(sample)
        rating_groups.setdefault(cohort, []).append(sample)
        if not coaching:
            games.append(
                {
                    **{
                        key: game[key]
                        for key in (
                            "id",
                            "white_name",
                            "black_name",
                            "date",
                            "color",
                            "result",
                            "termination",
                            "cohort",
                        )
                    },
                    "viewer_url": f"/analysis/games/{UUID(game['id'])}",
                    "contributions": {
                        key: value
                        for key, value in sample.units.items()
                        if key in ("score", "win", "draw", "loss_result", "time_forfeit")
                    },
                }
            )
    metrics = {}
    for key in ("score", "win", "draw", "loss_result", "time_forfeit"):
        units = [sample.units[key] for sample in samples if key in sample.units]
        numerator = sum(n for n, _ in units)
        denominator = sum(d for _, d in units)
        metrics[key] = {
            "value": metric_value(key, numerator, denominator),
            "numerator": numerator,
            "denominator": denominator,
            "games": len(units),
            "supported": len(units) >= GAME_FLOOR,
            "no_observed_variation": bool(denominator and numerator in (0, denominator)),
        }
    intervals = (
        bootstrap(samples, None, tuple(key for key, value in metrics.items() if value["supported"]))
        if not coaching
        else {}
    )
    for key, value in metrics.items():
        value["uncertainty"] = intervals.get(key)
    ratings = {}
    for cohort, group in rating_groups.items():
        rating = rating_summary(group, coaching=coaching)
        if rating.get("observation_count" if coaching else "observations"):
            ratings[cohort] = rating
    result = {"population": len(samples), "metrics": metrics, "ratings": ratings}
    if not coaching:
        result["games"] = games
    return result


def performance_report(
    corpus: dict[str, Any], filters: PerformanceFilters, *, coaching: bool = False
) -> dict[str, Any]:
    cohorts = corpus["cohorts"]
    result = {
        "version": VERSION,
        "cohorts": cohorts,
        "coverage": corpus["coverage"],
        "selected_profile": corpus["selected_profile"],
        "filters": filters.model_dump(mode="json", exclude={"evidence_game"}),
        "period": {
            "since": filters.since.isoformat() if filters.since else None,
            "until": filters.until.isoformat() if filters.until else None,
            "prior_since": filters.prior_since.isoformat() if filters.prior_since else None,
        },
        "method": {
            "game_floor": GAME_FLOOR,
            "move_floor": MOVE_FLOOR,
            "replicates": REPLICATES,
            "seed": SEED,
            "generator": "Python random.Random (MT19937)",
            "python": platform.python_version(),
            "session_minutes": SESSION_MINUTES,
            "concentration_percent": CONCENTRATION,
            "points_per_expectation": SCALE,
        },
    }
    if not cohorts or (len(cohorts) != 1 and not filters.dashboard):
        return {**result, "status": "empty" if not cohorts else "select_cohort"}
    group = (
        cohorts[corpus["selected_cohort"]] if filters.dashboard else next(iter(cohorts.values()))
    )
    dimensions = group["dimensions"]
    rated_pool = has_rated_pool(dimensions)
    comparable_metadata = (
        all(
            dimensions[key] is not None
            for key in ("category", "control", "rated", "variant", "start_type")
        )
        and dimensions["setting"] != "unknown"
    )
    evidence_game = filters.evidence_game.hex if filters.evidence_game else None
    samples: dict[str, list[GameSample]] = {"current": [], "prior": []}
    verification_tiers: dict[str, Any] = dict(corpus.get("verification_tiers", {}))
    for game in corpus["games"]:
        sample = (
            game
            if isinstance(game, GameSample)
            else sample_game(game, rated_pool, game["id"] == evidence_game, verification_tiers)
        )
        samples[sample.game["window"]].append(sample)
    current = window_report(
        samples["current"],
        evidence_game,
        verification_tiers,
        dashboard=filters.dashboard,
        coaching=coaching,
    )
    prior = comparison = None
    if filters.compare:
        prior = window_report(
            samples["prior"], evidence_game, verification_tiers, dashboard=filters.dashboard
        )
        comparison = difference_report(
            samples["current"], samples["prior"], current, prior, comparable_metadata
        )
    if filters.dashboard:
        source_windows = {}
        for label, window in (("current", current), ("prior", prior)):
            if window is None:
                continue
            source_window = source_results(
                corpus["source_games"], cohorts, label, coaching=coaching
            )
            if len(cohorts) == 1:
                for key in source_window["metrics"]:
                    source_window["metrics"][key] = window["metrics"][key]
            source_windows[label] = source_window
        result.update(
            selected_cohort=group["id"],
            selected_depth=corpus["selected_depth"],
            source_results=source_windows,
        )
    return {
        **result,
        "status": (
            "select_profile"
            if corpus["selected_profile"] is None and group["profiles"]
            else "unavailable_profile"
            if filters.analysis_profile and filters.analysis_profile not in group["profiles"]
            else corpus["depth_status"] or "ready"
        ),
        "verification_tiers": verification_tiers,
        "current": current,
        "prior": prior,
        "comparison": comparison,
        **(
            {}
            if coaching
            else {
                "manifest_id": identifier(
                    {
                        "version": VERSION,
                        "cohort": group["id"],
                        "profile": corpus["selected_profile"],
                        "filters": result["filters"],
                        "current": [
                            {k: v for k, v in g.items() if k != "evidence"}
                            for g in current["games"]
                        ],
                        "prior": [
                            {k: v for k, v in g.items() if k != "evidence"} for g in prior["games"]
                        ]
                        if prior
                        else [],
                    }
                )
            }
        ),
    }


def render_evidence(
    sample: GameSample, top_boundary: tuple[int, str, int] | None
) -> dict[str, Any]:
    game = sample.game
    run = game["run"]
    game_url = f"/analysis/games/{UUID(game['id'])}"
    viewer = f"{game_url}?run={UUID(run['id'])}" if run else game_url
    return {
        "viewer_url": viewer,
        "moves": [
            {
                **move,
                "notation": game.get("notation", {}).get(move["ply"]),
                "concentration_top": (
                    top_boundary is not None
                    and move["loss"] is not None
                    and (-move["loss"], game["id"], move["ply"]) <= top_boundary
                ),
                "viewer_url": f"{viewer}&ply={move['ply']}",
            }
            for move in sample.moves
        ],
        "time_analytics": (
            {
                **clock,
                "records": [
                    {
                        **record,
                        "notation": game.get("notation", {}).get(record["ply"]),
                        "viewer_url": f"{viewer}{'&' if run else '?'}ply={record['ply']}",
                    }
                    for record in clock["records"]
                ],
            }
            if (clock := game.get("clock")) is not None
            else None
        ),
        "positions": run["position_inventory"] if run else [],
        "standard_position_indexes": run["standard_inventory"] if run else [],
        "phase_opening": sample.opening,
        "line_ranks": run["line_ranks"] if run else {},
        "reuse": run["reuse"] if run else {},
        "provider_results": game["provider_results"],
        "provider_winner": game["provider_winner"],
    }


def prepare_game(
    game: dict[str, Any],
    dimensions: dict[str, Any],
    tiers: dict[str, Any],
    *,
    coaching: bool = False,
) -> GameSample:
    """Retain sufficient statistics and the reporting manifest, releasing replay evidence."""
    sample = sample_game(game, has_rated_pool(dimensions), False, tiers, coaching=coaching)
    game.pop("clock", None)
    if run := game["run"]:
        sample.game["run"] = {"id": run["id"]}
    return sample
