"""Recorded debit summaries and jointly eligible, game-clustered associations."""

import random
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from backend.modules.performance.evidence import SCALE
from backend.modules.performance.phases import PHASES, position_state
from backend.modules.performance.statistics import MAJOR, bootstrap_interval, ratio

NEAR_BEST = 60  # 0.03 in native WDL expectation units.
PRESSURE_BANDS = ("pressure", "normal")
DEBIT_BANDS = ("rapid", "intermediate", "prolonged")
TIME_MEANS = ("debit_seconds", *(f"debit_seconds/{p}" for p in PHASES), "critical_debit_seconds")
TIME_FREQUENCIES = (*PRESSURE_BANDS, *DEBIT_BANDS)
TIMING_NAMES = tuple(f"time:{name}" for name in (*TIME_MEANS, *TIME_FREQUENCIES))

COVERAGE_FIELDS = (
    "decisions",
    "known_phase",
    "critical_selected",
    "eligible_debits",
    "debit_with_phase",
    "debit_with_selected_replay",
    "debit_with_loss",
    "debit_with_label",
    "debit_with_multipv",
    "debit_with_loss_and_multipv",
    "debit_with_label_and_multipv",
    "critical_eligible_debits",
    "pressure_ambiguous",
    "debit_band_ambiguous",
)

Slice = tuple[str, str, str]  # Phase, Before state, near-best bucket.
Cell = tuple[Slice, int]  # 0 = rapid, 1 = intermediate.
ContrastKey = tuple[str, str]  # Slice or search tier, quality metric.


def collect_clock(
    game: dict[str, Any],
    add: Callable[[str, float], None],
    include_evidence: bool,
    tier_key: Callable[[Any], str],
    *,
    include_associations: bool = True,
) -> dict[str, Any] | None:
    clock = game.get("clock")
    if clock is None:
        return None
    run = game["run"]
    by_ply = {m["ply"]: m for m in run["moves"]} if run else {}
    exclusions: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    coverage: Counter[str] = Counter()
    strata: dict[ContrastKey, dict[Cell, tuple[float, int]]] = defaultdict(dict)
    tiers: dict[str, Any] = {}

    for record in clock["records"]:
        coverage["decisions"] += 1
        move = by_ply.get(record["ply"])
        phase = record["phase"]
        critical = bool(move and move["flags"])
        loss = move["loss"] if move else None
        label = move["label"] if move else None
        state = position_state(move["before"]) if move and include_associations else "unknown"
        tier = move["clock_alternative_tier"] if move else None
        eligible = record["debit_ms"] is not None
        coverage["known_phase"] += phase != "unknown"
        coverage["critical_selected"] += critical
        if include_evidence:
            record.update(
                critical_flags=move["flags"] if move else [],
                before=move["before"] if move else None,
                after=move["after"] if move else None,
                verification_status=move["status"] if move else None,
                standard_loss=loss,
                preliminary_label=label,
                position_state=state,
                multipv=None,
            )
        tier_id = None
        bucket = ""
        if include_associations and tier is not None and run is not None and move is not None:
            pid, values, *_ = move["alternatives"]
            best = max(values)
            q = sum(best - value <= NEAR_BEST for value in values)
            tier_id = tier_key(tier)
            bucket = "one" if q == 1 else "multiple"
            if include_evidence:
                record["multipv"] = {
                    "position_id": pid,
                    "tier_id": tier_id,
                    "tier": tier,
                    "near_best": q,
                    "expectations": values,
                    "line_ranks": run["line_ranks"][pid],
                }
        if not eligible:
            exclusions[record["exclusions"][0]] += 1
            flags.update(record["exclusions"])
            continue
        band = record["band"]
        pressure = record["pressure"]
        seconds = record["debit_ms"] / 1000
        coverage["eligible_debits"] += 1
        coverage["debit_with_phase"] += phase != "unknown"
        coverage["debit_with_selected_replay"] += move is not None
        coverage["debit_with_loss"] += loss is not None
        coverage["debit_with_label"] += label is not None
        coverage["debit_with_multipv"] += tier is not None
        coverage["debit_with_loss_and_multipv"] += tier is not None and loss is not None
        coverage["debit_with_label_and_multipv"] += tier is not None and label is not None
        coverage["critical_eligible_debits"] += critical
        coverage["pressure_ambiguous"] += pressure == "ambiguous"
        coverage["debit_band_ambiguous"] += band == "ambiguous"
        add("time:debit_seconds", seconds)
        add(f"time:debit_seconds/{phase}", seconds)
        if critical:
            add("time:critical_debit_seconds", seconds)
        if pressure in PRESSURE_BANDS:
            for name in PRESSURE_BANDS:
                add(f"time:{name}", float(pressure == name))
        if band in DEBIT_BANDS:
            for name in DEBIT_BANDS:
                add(f"time:{name}", float(band == name))
        if band not in ("rapid", "intermediate") or state == "unknown" or phase == "unknown":
            continue
        groups = [("overall", ""), (phase, "")]
        if tier_id is not None and loss is not None:
            scope = f"multipv/{tier_id}"
            tiers[scope] = tier
            groups.append((scope, bucket))
        side = int(band == "intermediate")
        for group, bucket in groups:
            key = ((phase, state, bucket), side)
            for metric, value in (
                ("loss", loss),
                ("preliminary_major", int(label in MAJOR) if label else None),
            ):
                if value is not None:
                    cells = strata[group, metric]
                    total, n = cells.get(key, (0.0, 0))
                    cells[key] = (total + value, n + 1)

    return {
        "coverage": coverage,
        "exclusions": exclusions,
        "exclusion_flags": flags,
        "cells": dict(strata),
        "tiers": tiers,
    }


def contrast_values(
    sums: list[float], counts: list[int], scale: float
) -> tuple[float | None, float | None]:
    n_total, m_total = sum(counts[::2]), sum(counts[1::2])
    weighted = common = 0.0
    for i in range(0, len(counts), 2):
        n, m = counts[i], counts[i + 1]
        if n and m:
            common += n + m
            weighted += (n + m) * (sums[i] / n - sums[i + 1] / m)
    return (
        (sum(sums[::2]) / n_total - sum(sums[1::2]) / m_total) * scale
        if n_total and m_total
        else None,
        weighted / common * scale if common else None,
    )


def resampled_contrasts(
    rows: list[dict[Cell, tuple[float, int]]],
    strata: list[Slice],
    scale: float,
    seed: int,
    replicates: int,
) -> dict[str, Any]:
    rng = random.Random(seed)
    draws: tuple[list[float], list[float]] = ([], [])
    indices = {(stratum, side): i * 2 + side for i, stratum in enumerate(strata) for side in (0, 1)}
    encoded = [
        [(indices[key], total, count) for key, (total, count) in row.items()] for row in rows
    ]
    width = len(indices)
    game_indices = range(len(rows))
    for _ in range(replicates):
        sums = [0.0] * width
        counts = [0] * width
        for i, weight in Counter(rng.choices(game_indices, k=len(rows))).items():
            for j, total, count in encoded[i]:
                sums[j] += total * weight
                counts[j] += count * weight
        for values, measured in zip(draws, contrast_values(sums, counts, scale), strict=True):
            if measured is not None:
                values.append(measured)
    return {
        name: bootstrap_interval(values, replicates)
        for name, values in zip(("unadjusted", "adjusted"), draws, strict=True)
    }


def contrast_report(
    rows: list[dict[Cell, tuple[float, int]]],
    metric: str,
    game_floor: int,
    move_floor: int,
    seed: int,
    replicates: int,
) -> dict[str, Any]:
    totals: dict[Cell, float] = defaultdict(float)
    counts: Counter[Cell] = Counter()
    for row in rows:
        for key, (num, den) in row.items():
            totals[key] += num
            counts[key] += den
    strata = sorted({key[0] for key in counts})
    common = {key for key in strata if counts[key, 0] and counts[key, 1]}
    scale = 100 / SCALE if metric == "loss" else 100.0
    sides = {}
    for side, name in enumerate(("rapid", "intermediate")):
        fields = {}
        for label, subset in (("all", strata), ("common", sorted(common))):
            keys = {(key, side) for key in subset}
            n = sum(counts[key] for key in keys)
            games = sum(not keys.isdisjoint(row) for row in rows)
            total = sum(totals[key] for key in keys)
            supported = n >= move_floor and games >= game_floor
            fields[label] = {
                "numerator": total,
                "denominator": n,
                "games": games,
                "value": total / n * scale if supported else None,
                "supported": supported,
            }
        sides[name] = fields
    supported = all(side["common"]["supported"] for side in sides.values())
    ordered = [(key, side) for key in strata for side in (0, 1)]
    unadjusted, adjusted = contrast_values(
        [totals[key] for key in ordered], [counts[key] for key in ordered], scale
    )
    uncertainty = resampled_contrasts(rows, strata, scale, seed, replicates) if supported else None
    return {
        "supported": supported,
        "sides": sides,
        "strata": [
            {
                "phase": key[0],
                "before_state": key[1],
                "near_best": key[2] or None,
                "rapid": counts[key, 0],
                "intermediate": counts[key, 1],
                "common": key in common,
            }
            for key in strata
        ],
        "dropped_strata": len(strata) - len(common),
        "unadjusted": unadjusted if supported else None,
        "adjusted": adjusted if supported else None,
        "uncertainty": uncertainty,
        "interpretation": (
            "Insufficient jointly eligible rapid and intermediate decisions on common support."
            if not supported or adjusted is None
            else f"Rapid minus intermediate is {adjusted:+.2f} percentage points "
            "after standardizing across common strata. This describes an observed association."
        ),
    }


def window_clock_report(
    samples: list[Any],
    bootstrap: Callable[..., dict[str, Any]] | None,
    game_floor: int,
    move_floor: int,
    seed: int,
    replicates: int,
    *,
    include_associations: bool = True,
) -> dict[str, Any]:
    archives = [sample.timing for sample in samples if sample.timing is not None]
    coverage: Counter[str] = Counter()
    exclusions: Counter[str] = Counter()
    flags: Counter[str] = Counter()
    tiers: dict[str, Any] = {}
    for entry in archives:
        coverage.update(entry["coverage"])
        exclusions.update(entry["exclusions"])
        flags.update(entry["exclusion_flags"])
        tiers.update(entry["tiers"])
    means: dict[str, Any] = {}
    frequencies: dict[str, Any] = {}
    metrics = {}
    for key in TIMING_NAMES:
        name = key.split(":", 1)[1]
        units = [sample.units[key] for sample in samples if key in sample.units]
        total = sum(n for n, _ in units)
        count = sum(d for _, d in units)
        supported = len(units) >= game_floor and count >= move_floor
        mean = name in TIME_MEANS
        unit = "seconds" if mean else "percent"
        value = ratio(total * (1 if mean else 100), count) if supported else None
        entry = metrics[key] = {
            "value": value,
            "numerator": total,
            "denominator": count,
            "games": len(units),
            "supported": supported,
            "unit": unit,
            "interpretation": (
                f"{value:.2f} {unit} across {count} eligible decisions in {len(units)} games."
                if value is not None
                else f"Insufficient support across {count} decisions in {len(units)} games."
            ),
        }
        (means if mean else frequencies)[name] = entry
    intervals = (
        bootstrap(samples, None, tuple(k for k, m in metrics.items() if m["supported"]))
        if bootstrap
        else {}
    )
    for key, entry in metrics.items():
        entry["uncertainty"] = intervals.get(key)
    associations = {}
    scopes = ("overall", *PHASES[:-1], *sorted(tiers)) if include_associations else ()
    ordered_samples = (
        sorted(samples, key=lambda x: (x.game["date"] or "", x.game["id"])) if scopes else []
    )
    for scope in scopes:
        associations[scope] = {
            metric: contrast_report(
                [
                    entry["cells"].get((scope, metric), {}) if entry else {}
                    for entry in (sample.timing for sample in ordered_samples)
                ],
                metric,
                game_floor,
                move_floor,
                seed,
                replicates,
            )
            for metric in ("loss", "preliminary_major")
        }
    return {
        "scope": "rated_standard_chess_com_rapid_10_plus_0",
        "status": "archive_coverage" if archives else "no_supported_archive_games",
        "coverage": {
            **{name: coverage[name] for name in COVERAGE_FIELDS},
            "archive_games": len(archives),
            "outside_archive_games": len(samples) - len(archives),
            "games_with_eligible_debits": sum(
                bool(a["coverage"]["eligible_debits"]) for a in archives
            ),
            "full_clock_and_phase_games": sum(
                bool(a["coverage"]["decisions"])
                and a["coverage"]["decisions"] == a["coverage"]["debit_with_phase"]
                for a in archives
            ),
        },
        "first_exclusions": dict(exclusions),
        "exclusion_flags": dict(flags),
        "means": means,
        "frequencies": frequencies,
        **(
            {
                "rapid_vs_intermediate": associations,
                "selected_multipv_tiers": tiers,
                "multipv_interpretation": (
                    "MultiPV comparisons describe selected critical positions with "
                    "validated stored lines in the stated search tier. "
                    "Near-best counts refer to the searched alternatives."
                ),
            }
            if include_associations
            else {}
        ),
        "interpretation": (
            "Recorded clock debits describe changes in archived clock readings. "
            + (
                " Review supporting decisions and their clock and evaluation evidence."
                if include_associations
                else ""
            )
        ),
    }


def historical_clock_metrics(report: dict[str, Any]) -> dict[str, Any]:
    return {
        f"time:{key}": value
        for family in ("means", "frequencies")
        for key, value in report.get("time_analytics", {}).get(family, {}).items()
    }
