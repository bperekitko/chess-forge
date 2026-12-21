"""Opening checkpoints and descriptive Before-phase quality from stored evidence."""

import json
from collections import Counter
from collections.abc import Callable
from statistics import median
from typing import Any

from backend.modules.performance.corpus import identifier
from backend.modules.performance.statistics import (
    ADVANTAGE,
    DISADVANTAGE,
    MAJOR,
    SIGNIFICANT,
    group_material,
)

CHECKPOINTS = {10: 20, 15: 30}
PHASES = ("opening", "middlegame", "endgame", "unknown")
STATES = ("disadvantaged", "interior", "advantaged", "unknown")


def position_state(before: list[Any] | None) -> str:
    if before is None:
        return "unknown"
    if before[0] <= DISADVANTAGE:
        return "disadvantaged"
    if before[0] >= ADVANTAGE:
        return "advantaged"
    return "interior"


def material_key(kind: str, material: tuple[Any, ...]) -> str:
    return f"{kind}/{json.dumps(material, separators=(',', ':'))}"


def opening_evidence(game: dict[str, Any]) -> dict[str, Any]:
    run = game["run"]
    start = game.get("start_type")
    checkpoints = {}
    for number, index in CHECKPOINTS.items():
        observation = run["trace"].get(index) if run and start == "standard" else None
        status = (
            "excluded_start"
            if start != "standard"
            else "ended_early"
            if game["plies"] < index
            else "eligible"
            if observation is not None
            else "missing_evidence"
        )
        checkpoints[str(number)] = {
            "status": status,
            "position_index": index,
            "phase": run["phases"][index] if run and index < len(run["phases"]) else None,
            "observation": observation,
        }

    first: dict[str, Any] = {"status": "excluded_start", "reason": start}
    if start == "standard":
        first = {"status": "unknown", "reason": "missing_replay"}
        if run:
            end = next(
                (i for i, phase in enumerate(run["phases"]) if phase != "opening"),
                run["plies"],
            )
            first = {"status": "unknown", "reason": "no_opening_decisions", "segment_end": end}
            for move in run["moves"]:
                ply = move["ply"]
                if ply > end:
                    break
                if move["loss"] is None:
                    first.update(reason="missing_standard_pair", ply=ply)
                    break
                if move["loss"] >= SIGNIFICANT:
                    same_root = move["same_root"]
                    resolved = same_root is not None and move["status"] == "verified"
                    opponent = "black" if game["color"] == "white" else "white"
                    first = {
                        "status": "event",
                        "segment_end": end,
                        "ply": ply,
                        "full_move": (ply + 1) // 2,
                        "before": move["before"],
                        "after": move["after"],
                        "verification_status": move["status"],
                        "confirmed_major": resolved and move["verified_label"] in MAJOR,
                        "confirmed_forced_loss": (
                            resolved and same_root[5] == opponent and same_root[4] != opponent
                        ),
                        "same_root": same_root if resolved else None,
                    }
                    break
                first.update(status="no_event", reason=None)
            if first.get("reason") == "missing_standard_pair":
                first["status"] = "unknown"
    return {"checkpoints": checkpoints, "first_error": first}


def quality_strata(move: dict[str, Any], *, include_exact_material: bool = True) -> list[str]:
    phase = move["phase"] or "unknown"
    strata = [phase, f"{phase}/{position_state(move['before'])}"]
    if move["material"] is not None and phase == "endgame":
        exact = move["material"]
        if include_exact_material:
            strata.append(material_key("exact", exact))
        strata.append(material_key("grouped", group_material(exact)))
    return strata


def collect_quality(
    moves: list[dict[str, Any]],
    source_decisions: int | None,
    add: Callable[[str, float], None],
    *,
    include_exact_material: bool = True,
) -> dict[str, Counter[str]]:
    coverage: dict[str, Counter[str]] = {}
    if source_decisions and not moves:
        for stratum in ("unknown", "unknown/unknown"):
            coverage[stratum] = Counter(decisions=source_decisions, missing_replay=source_decisions)
    game_loss: dict[str, Counter[str]] = {}
    for move in moves:
        tier = (
            identifier(move["verification_tier"])
            if move["same_root"] is not None and move["status"] == "verified"
            else None
        )
        for stratum in quality_strata(move, include_exact_material=include_exact_material):
            prefix = f"phase:{stratum}:"
            counts = coverage.setdefault(stratum, Counter())
            counts["decisions"] += 1
            if move["loss"] is not None:
                add(prefix + "loss", move["loss"])
                totals = game_loss.setdefault(stratum, Counter())
                totals["sum"] += move["loss"]
                totals["pairs"] += 1
                if move["label"] is not None:
                    add(prefix + "preliminary_major", float(move["label"] in MAJOR))
                else:
                    counts["unlabelled_pairs"] += 1
            else:
                counts[
                    "missing_before"
                    if move["before"] is None
                    else "missing_after"
                    if move["after"] is None
                    else "incompatible_pair"
                ] += 1
            status = move["status"] or "missing_label_record"
            counts[f"verification_status_{status}"] += 1
            if move["flags"] or status in ("verified", "unresolved"):
                counts["verification_selected"] += 1
            reason = move.get("verification_reason")
            attempted = move.get("verification_attempt_evidence") or tier is not None
            if attempted:
                counts["verification_with_linked_search"] += 1
            if reason:
                counts[f"verification_reason_{reason}"] += 1
            if reason in ("candidate_budget", "grouped_with_preceding_forcing_line") or (
                reason == "active_search_budget" and not attempted
            ):
                counts["verification_skipped"] += 1
            if tier is not None:
                counts["verification_resolved"] += 1
                if move["verified_label"] is not None:
                    add(prefix + f"verified_major@{tier}", float(move["verified_label"] in MAJOR))
                else:
                    counts["verification_unlabelled"] += 1
            elif status == "verified":
                counts["verification_ineligible"] += 1
    for stratum, totals in game_loss.items():
        add(f"phase:{stratum}:game_weighted_loss", totals["sum"] / totals["pairs"])
    return coverage


def collect_opening(opening: dict[str, Any], add: Callable[[str, float], None]) -> None:
    observations = []
    for move, checkpoint in opening["checkpoints"].items():
        if observation := checkpoint["observation"]:
            add(f"snapshot_{move}", observation[0])
            observations.append(observation[0])
    if len(observations) == 2:
        add("snapshot_change", observations[1] - observations[0])
    first = opening["first_error"]
    if first["status"] in ("event", "no_event"):
        add("first_error_rate", float(first["status"] == "event"))
    if first["status"] == "event":
        add("first_error_median", first["full_move"])


def window_report(
    samples: list[Any],
    bootstrap: Callable[..., dict[str, Any]] | None,
    metric_value: Callable[[str, float, int], float | None],
    game_floor: int,
    move_floor: int,
    *,
    coaching: bool = False,
) -> dict[str, Any]:
    totals: Counter[str] = Counter()
    units: Counter[str] = Counter()
    games: Counter[str] = Counter()
    counts: dict[str, Counter[str]] = {}
    checkpoint_status: dict[str, Counter[str]] = {str(n): Counter() for n in CHECKPOINTS}
    first_status: Counter[str] = Counter()
    first_reasons: Counter[str] = Counter()
    first_moves = []

    for sample in samples:
        for key, (total, size) in sample.units.items():
            if key.startswith(("phase:", "snapshot_", "first_error_")):
                totals[key] += total
                units[key] += size
                games[key] += 1
        for stratum, coverage in sample.phase_coverage.items():
            counts.setdefault(stratum, Counter()).update(coverage)
        for move, checkpoint in sample.opening.get("checkpoints", {}).items():
            checkpoint_status[move][checkpoint["status"]] += 1
        if first := sample.opening.get("first_error"):
            first_status[first["status"]] += 1
            if reason := first.get("reason"):
                first_reasons[reason] += 1
            if first["status"] == "event":
                first_moves.append(first["full_move"])
                first_status["confirmed_major"] += first["confirmed_major"]
                first_status["confirmed_forced_loss"] += first["confirmed_forced_loss"]

    supported = {
        key: games[key] >= game_floor
        and (
            not key.startswith("phase:")
            or (
                units[key.removesuffix("game_weighted_loss") + "loss"]
                if key.endswith(":game_weighted_loss")
                else units[key]
            )
            >= move_floor
        )
        for key in units
    }
    intervals = (
        bootstrap(samples, None, tuple(sorted(k for k, ok in supported.items() if ok)))
        if bootstrap
        else {}
    )

    def metric(key: str, review: str | None = None) -> dict[str, Any]:
        enough = supported.get(key, False)
        is_median = key == "first_error_median"
        value = None
        if enough:
            value = median(first_moves) if is_median else metric_value(key, totals[key], units[key])
        uncertainty = intervals.get(key)
        is_rate = (
            key.endswith(("preliminary_major", "first_error_rate")) or ":verified_major@" in key
        )
        constant_rate = is_rate and units[key] > 0 and totals[key] in (0, units[key])
        unit = "pp"
        if is_median:
            unit = "full moves"
        elif is_rate or key in ("snapshot_10", "snapshot_15"):
            unit = "%"
        if not units[key]:
            interpretation = "No eligible observations."
        elif value is None:
            interpretation = "Insufficient evidence for a supported estimate."
        else:
            interpretation = f"Observed {value:.2f} {unit} across {games[key]} contributing games."
        return {
            "value": value,
            "numerator": None if is_median else totals[key],
            "denominator": units[key],
            "games": games[key],
            "supported": enough,
            "uncertainty": uncertainty,
            "no_observed_variation": (
                (constant_rate if is_rate and units[key] else None)
                if coaching
                else constant_rate or bool(uncertainty and uncertainty["degenerate"])
            ),
            "interpretation": interpretation,
            **({"training_relevance": review if enough else None} if not coaching else {}),
        }

    verification: dict[str, list[str]] = {}
    for key in units:
        if ":verified_major@" in key:
            stratum, tier = key.removeprefix("phase:").split(":verified_major@")
            verification.setdefault(stratum, []).append(tier)

    def quality(stratum: str) -> dict[str, Any]:
        prefix = f"phase:{stratum}:"
        return {
            "coverage": dict(counts.get(stratum, {})),
            "loss": metric(
                prefix + "loss",
                "Review the linked decisions and their Before and After evaluations.",
            ),
            "game_weighted_loss": metric(prefix + "game_weighted_loss"),
            "preliminary_major": metric(
                prefix + "preliminary_major", "Review the moves with a preliminary major label."
            ),
            "verified_major_by_tier": {
                tier: metric(
                    prefix + f"verified_major@{tier}",
                    "Review the linked verification lines for these selected decisions.",
                )
                for tier in sorted(verification.get(stratum, ()))
            },
        }

    return {
        "opening_snapshots": {
            move: {
                **metric(
                    f"snapshot_{move}",
                    "Review the linked checkpoint positions in the supporting games.",
                ),
                "position_index": CHECKPOINTS[int(move)],
                "coverage": dict(status),
            }
            for move, status in checkpoint_status.items()
        },
        "paired_snapshot_change": metric(
            "snapshot_change", "Compare both checkpoint positions in each paired game."
        ),
        "first_opening_error": {
            "coverage": dict(first_status),
            "exclusion_reasons": dict(first_reasons),
            "rate": metric(
                "first_error_rate",
                "Review the first qualifying opening decisions in the supporting games.",
            ),
            "median_full_move": metric("first_error_median"),
        },
        "phases": {
            phase: {
                **quality(phase),
                "position_states": {state: quality(f"{phase}/{state}") for state in STATES},
            }
            for phase in PHASES
        },
        "endgame_material": {
            kind: [
                {"material": json.loads(key.split("/", 1)[1]), **quality(key)}
                for key in sorted(counts)
                if key.startswith(f"{kind}/")
                and (not coaching or supported.get(f"phase:{key}:loss", False))
            ]
            for kind in (("grouped",) if coaching else ("exact", "grouped"))
        },
    }


def historical_metrics(window: dict[str, Any] | None) -> dict[str, Any]:
    if window is None:
        return {}
    first = window["first_opening_error"]
    return {
        **{f"snapshot_{move}": metric for move, metric in window["opening_snapshots"].items()},
        "snapshot_change": window["paired_snapshot_change"],
        "first_error_rate": first["rate"],
        "first_error_median": first["median_full_move"],
        **{
            f"phase:{phase}:{name}": metrics[name]
            for phase, metrics in window["phases"].items()
            for name in ("loss", "game_weighted_loss", "preliminary_major")
        },
    }
