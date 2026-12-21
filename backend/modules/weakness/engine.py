"""Versioned, read-only observations from one local Performance corpus."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any
from uuid import UUID

import chess

from backend.modules.performance.corpus import PerformanceFilters, identifier, read_corpus
from backend.modules.performance.evidence import SCALE
from backend.modules.performance.phases import PHASES, material_key, opening_evidence
from backend.modules.performance.report import (
    GAME_FLOOR,
    MOVE_FLOOR,
    REPLICATES,
    SEED,
    GameSample,
    prepare_game,
)
from backend.modules.performance.statistics import (
    ADVANTAGE,
    DISADVANTAGE,
    SIGNIFICANT,
    group_material,
    interval_bounds,
    ratio,
    recovery,
    source_score,
    termination,
    time_forfeit,
    trigger,
)
from backend.modules.performance.time_analytics import collect_clock, contrast_report
from backend.modules.weakness.tactics import mating_evidence

MOVE_METRICS = (
    "missed_mate_in_one",
    "allowed_mate_in_one",
    "opening",
    "endgame",
    "defensive",
    "clock_rapid",
    "clock_intermediate",
)
GAME_METRICS = ("opening_episode", "conversion", "conversion_filtered", "recovery", "forfeit")
VERSION = "weakness-observations-v1"


def summarize(rows: list[dict[str, Any]], unit: str) -> dict[str, Any]:
    known = [row for row in rows if row["error"] is not None]
    errors = [row for row in known if row["error"]]
    games = len({row["game"] for row in known})
    severity = [row["severity"] for row in errors if row["severity"] is not None]
    supported = games >= GAME_FLOOR and (unit == "game" or len(known) >= MOVE_FLOOR)
    unknown = len(rows) - len(known)
    complete = len(severity) == len(errors)
    return {
        "unit": unit,
        "severity_unit": "expected_score_pp" if unit == "decision" else "failure",
        "known": len(known),
        "unknown": unknown,
        "success": len(known) - len(errors),
        "errors": len(errors),
        "games": games,
        "error_games": len({row["game"] for row in errors}),
        "supported": supported,
        "rate": ratio(len(errors), len(known)) if supported else None,
        "rate_bounds": interval_bounds(len(errors), len(known), unknown) if supported else None,
        "severity_count": len(severity),
        "severity": mean(severity) if supported and complete and severity else None,
        "cost": ratio(sum(severity), len(known)) if supported and complete else None,
    }


def replay(game: dict[str, Any]) -> tuple[dict[int, dict[str, Any]], str | None]:
    if game["color"] not in ("white", "black"):
        return {}, "unconfirmed_color"
    if not game.get("initial_fen") or not game.get("replay_fingerprint_valid"):
        return {}, "missing_or_inconsistent_history"
    try:
        board = chess.Board(game["initial_fen"])
        if not board.is_valid():
            return {}, "invalid_start"
        decisions = {}
        for ply, (stored_ply, uci) in enumerate(game["source_moves"], 1):
            if ply != stored_ply or board.is_game_over(claim_draw=False):
                return {}, "invalid_history"
            move = board.parse_uci(uci)
            if not move:
                return {}, "invalid_history"
            if board.turn == (game["color"] == "white"):
                decisions[ply] = {
                    "position": board.epd(),
                    "san": board.san(move),
                    "uci": uci,
                    "tactical_evidence": mating_evidence(board, move),
                    "played_reply": (
                        game["source_moves"][ply][1] if ply < len(game["source_moves"]) else None
                    ),
                }
            board.push(move)
        if len(game["source_moves"]) != game["plies"]:
            return {}, "incomplete_history"
        return decisions, None
    except ValueError:
        return {}, "illegal_history"


def observation(
    game: str, error: bool | None, severity: float | None, **details: Any
) -> dict[str, Any]:
    return {"game": game, "error": error, "severity": severity if error else None, **details}


def episodes(
    game: dict[str, Any],
    own: list[dict[str, Any]],
    items: dict[str, list[dict[str, Any]]],
    coverage: Counter[str],
    *,
    include_evidence: bool = True,
) -> dict[str, Any]:
    gid = game["id"]
    score, ending = source_score(game), termination(game)
    forfeit, forfeiting_side = time_forfeit(game, ending)
    items["forfeit"].append(
        observation(
            gid,
            forfeit if score is not None else None,
            1,
            **(
                {"ending": ending, "score": score, "forfeiting_side": forfeiting_side}
                if include_evidence
                else {}
            ),
        )
    )
    states = {}
    if game["start_type"] == "standard":
        first = opening_evidence(game)["first_error"]
        state = first["status"]
        items["opening_episode"].append(
            observation(
                gid,
                state == "event" if state != "unknown" else None,
                1,
                **(first if include_evidence else {}),
            )
        )
    for category, qualifies in (
        ("conversion", lambda b: b >= ADVANTAGE),
        ("recovery", lambda b: b <= DISADVANTAGE),
    ):
        status, ply = trigger(own, qualifies)
        states[category] = status
        coverage[f"{category}_trigger_{status}"] += 1
        if ply is None:
            continue
        if category == "conversion":
            details = {}
            if include_evidence:
                details = {
                    "ply": ply,
                    "score": score,
                    "ending": ending,
                    "later_crossings": [
                        m["ply"]
                        for m in own
                        if m["ply"] >= ply
                        and m["loss"] is not None
                        and m["before"][0] >= ADVANTAGE > m["after"][0]
                    ],
                }
            row = observation(gid, score != 1 if score is not None else None, 1, **details)
            items[category].append(row)
            if ending not in ("time", "administrative"):
                items["conversion_filtered"].append(row)
            else:
                coverage["conversion_filtered_ending"] += 1
        else:
            trace = game["run"]["trace"]
            outcome, crossing, actor, gap, swing = recovery(
                trace, ply, game["plies"], {m["ply"] for m in own}
            )
            items[category].append(
                observation(
                    gid,
                    outcome == "no" if outcome != "unknown" else None,
                    1,
                    **(
                        {
                            "ply": ply,
                            "crossing": crossing,
                            "crossing_position": trace.get(crossing),
                            "actor": actor,
                            "gap": gap,
                            "swing_pp": swing * 100 / SCALE if swing is not None else None,
                        }
                        if include_evidence
                        else {}
                    ),
                )
            )
    return states


def first_nonopening(game: dict[str, Any]) -> int:
    run = game["run"]
    return (
        next((i for i, phase in enumerate(run["phases"]) if phase != "opening"), game["plies"])
        if run
        else 0
    )


def descriptive_labels(
    move: dict[str, Any], opening: bool, clock: dict[str, Any] | None
) -> list[str]:
    labels = []
    if opening:
        labels.append("opening")
    if move["phase"] == "endgame":
        labels.append("endgame")
    if move["before"] is not None and move["before"][0] <= DISADVANTAGE:
        labels.append("defensive")
    if (
        clock is not None
        and move["loss"] is not None
        and clock["debit_ms"] is not None
        and clock["band"] in ("rapid", "intermediate")
        and clock["phase"] != "unknown"
    ):
        labels.append(f"clock_{clock['band']}")
    return labels


def move_observations(
    game: dict[str, Any],
    decisions: dict[int, dict[str, Any]],
    items: dict[str, list[dict[str, Any]]],
    groups: dict[str, list[dict[str, Any]]],
    coverage: Counter[str],
    review: dict[str, list[dict[str, Any]]],
) -> dict[int, dict[str, Any]]:
    gid, run = game["id"], game["run"]
    by_ply = {m["ply"]: m for m in run["moves"]} if run else {}
    opening_end = first_nonopening(game)
    clocks = {r["ply"]: r for r in game.get("clock", {}).get("records", ())}
    evidence = {}
    for ply, decision in decisions.items():
        move = by_ply.get(ply)
        loss = move["loss"] if move else None
        loss_pp = loss * 100 / SCALE if loss is not None else None
        error = loss >= SIGNIFICANT if loss is not None else None
        labels = {key: value[0] for key, value in decision["tactical_evidence"].items()}
        event = {
            **decision,
            "ply": ply,
            "analysis": move,
            "standard_loss_pp": loss_pp,
            "labels": labels,
            "viewer": f"/analysis/games/{UUID(gid)}?"
            + (f"run={UUID(run['id'])}&" if run else "")
            + f"ply={ply}",
        }
        evidence[ply] = event
        if loss is None:
            event["standard_exclusion"] = (
                game["analysis_exclusion"] if move is None else "missing_or_incompatible_pair"
            )
        coverage["source_decisions"] += 1
        coverage["missing_standard_pair" if loss is None else "standard_pair"] += 1
        coverage["missing_before" if not move or move["before"] is None else "known_before"] += 1
        clock = clocks.get(ply)
        if clock is not None:
            event["clock"] = clock
            if loss is not None and clock["band"] == "ambiguous":
                coverage["clock_joined_debit_band_ambiguous"] += 1
        if move is not None:
            row = observation(gid, error, loss_pp, ply=ply)
            opening = game["start_type"] == "standard" and ply <= opening_end
            labels.update(dict.fromkeys(descriptive_labels(move, opening, clock), error))
            if opening:
                groups[
                    material_key("opening_position", (game["color"], decision["position"]))
                ].append(row)
            if move["phase"] == "endgame":
                material = move["material"]
                if material is not None:
                    groups[material_key("endgame_exact", material)].append(row)
                    groups[material_key("endgame_group", group_material(material))].append(row)
            if move["phase"] == "middlegame" and loss is not None:
                review["strategy"].append({"game": gid, "ply": ply, "standard_screen": error})
            pid = move.get("calculation_position")
            if pid:
                review["calculation"].append(
                    {
                        "game": gid,
                        "ply": ply,
                        "standard_screen": error,
                        "position_id": pid,
                        "full_root": move["calculation_full_root"],
                    }
                )
        for label, outcome in labels.items():
            items[label].append(observation(gid, outcome, loss_pp, ply=ply))
    return evidence


def window_observations(games: list[dict[str, Any]], variant: str) -> dict[str, Any]:
    items: dict[str, list[dict[str, Any]]] = {name: [] for name in (*MOVE_METRICS, *GAME_METRICS)}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    coverage: Counter[str] = Counter()
    clocks: dict[str, list[Any]] = {scope: [] for scope in ("overall", *PHASES[:-1])}
    review: dict[str, list[dict[str, Any]]] = {"strategy": [], "calculation": []}
    evidence = {}
    for game in sorted(games, key=lambda g: g["id"]):
        gid = game["id"]
        if gid in evidence:
            continue
        decisions, issue = replay(game) if variant == "standard" else ({}, "unsupported_variant")
        original_run = game["run"]
        if issue:
            game = {**game, "run": None}
        run = game["run"]
        coverage["games"] += 1
        coverage["compatible_run" if run else "missing_compatible_run"] += 1
        if issue:
            coverage[issue] += 1
        states = episodes(game, run["moves"] if run else [], items, coverage)
        moves = move_observations(game, decisions, items, groups, coverage, review)
        clock = collect_clock(game, lambda _name, _value: None, False, identifier)
        if clock is not None:
            for scope, cells in clocks.items():
                cells.append(clock["cells"].get((scope, "loss"), {}))
            coverage.update({f"clock_{key}": value for key, value in clock["coverage"].items()})
            coverage.update(
                {f"clock_exclusion_{key}": value for key, value in clock["exclusions"].items()}
            )
        else:
            coverage["clock_outside_archive_scope"] += 1
        evidence[gid] = {
            **{
                key: value
                for key, value in game.items()
                if key not in ("run", "source_moves", "clock", "window")
            },
            "run": run["id"] if run else None,
            "analysis_exclusion": issue or game["analysis_exclusion"],
            "excluded_run": original_run["id"] if issue and original_run else None,
            "replay_exclusion": issue,
            "triggers": states,
            "moves": moves,
            "clock_source": {
                key: value for key, value in game.get("clock", {}).items() if key != "records"
            }
            or None,
            "lines": run.get("review_lines", {}) if run else {},
            "line_ranks": run.get("line_ranks", {}) if run else {},
            "standard_trace": run["trace"] if run else {},
            "position_inventory": run.get("position_inventory", []) if run else [],
            "run_completed_at_ms": run.get("finished") if run else None,
            "reuse": run.get("reuse", {}) if run else {},
        }
    review["conversion"] = [
        {"game": row["game"], "ply": row["ply"]} for row in items["conversion"] if row["error"]
    ]
    summary = {
        name: summarize(rows, "game" if name in GAME_METRICS else "decision")
        for name, rows in items.items()
    }
    return {
        "coverage": dict(coverage),
        "evidence": evidence,
        "metrics": summary,
        "observations": items,
        "strata": {
            key: summarize(rows, "decision") | {"observations": rows}
            for key, rows in sorted(groups.items())
        },
        "rapid_intermediate": contrast_report(
            clocks["overall"], "loss", GAME_FLOOR, MOVE_FLOOR, SEED, REPLICATES
        ),
        "rapid_intermediate_by_phase": {
            phase: contrast_report(clocks[phase], "loss", GAME_FLOOR, MOVE_FLOOR, SEED, REPLICATES)
            for phase in PHASES[:-1]
        },
        "review_candidates": review,
    }


COACHING_MOVE_METRICS = tuple(name for name in MOVE_METRICS if not name.endswith("_mate_in_one"))


def prepare_coaching_game(
    game: dict[str, Any], dimensions: dict[str, Any], tiers: dict[str, Any]
) -> GameSample:
    """Aggregate the existing outcome and compatible-move screens without tactical replay."""
    items: dict[str, list[dict[str, Any]]] = defaultdict(list)
    run = game["run"]
    moves = run["moves"] if run else []
    episodes(game, moves, items, Counter(), include_evidence=False)
    opening_end = first_nonopening(game)
    clocks = {row["ply"]: row for row in game.get("clock", {}).get("records", ())}
    for move in moves:
        opening = game["start_type"] == "standard" and move["ply"] <= opening_end
        labels = descriptive_labels(move, opening, clocks.get(move["ply"]))
        if labels:
            loss = move["loss"]
            row = observation(
                game["id"],
                None if loss is None else loss >= SIGNIFICANT,
                None if loss is None else loss * 100 / SCALE,
            )
            for label in labels:
                items[label].append(row)
    sample = prepare_game(game, dimensions, tiers, coaching=True)
    sample.coaching_observations = dict(items)
    return sample


def coaching_observations(samples: list[GameSample]) -> dict[str, Any]:
    coverage: Counter[str] = Counter()
    for sample in samples:
        coverage.update(sample.coverage)
    return {
        "coverage": dict(coverage),
        "metrics": {
            name: summarize(
                [row for sample in samples for row in sample.coaching_observations.get(name, ())],
                "game" if name in GAME_METRICS else "decision",
            )
            for name in (*COACHING_MOVE_METRICS, *GAME_METRICS)
        },
    }


def observation_method() -> dict[str, Any]:
    return {
        "version": VERSION,
        "methodology": "09.6.3a / 09.6.2 operational rules approved for 09.6.3b",
        "expectation_scale": SCALE,
        "versions": {"chess": chess.__version__, "clock": "chess-com-archive-10+0-v1"},
        "thresholds": {"conversion_before": 0.8, "defense_before": 0.2, "recovery": 0.5},
        "clock_units": {"debit": "ms", "adjusted_contrast": "expected_score_pp"},
        "standard_loss_screen_pp": SIGNIFICANT * 100 / SCALE,
        "floors": {"games": GAME_FLOOR, "decisions": MOVE_FLOOR},
    }


def observation_report(database: Path, filters: PerformanceFilters) -> dict[str, Any]:
    """Evaluate the selected cohort and analysis profile in a consistent read-only snapshot."""
    corpus = read_corpus(database, filters, include_observation_inputs=True)
    return describe_observations(corpus, filters)


def describe_observations(corpus: dict[str, Any], filters: PerformanceFilters) -> dict[str, Any]:
    """Apply the existing descriptive rules to an already selected corpus."""
    cohort = corpus.get("selected_cohort")
    group = corpus["cohorts"].get(cohort, {})
    profile = corpus["selected_profile"]
    dimensions = group.get("dimensions", {})
    return {
        **observation_method(),
        "filters": filters.model_dump(mode="json"),
        "cohort": cohort,
        "dimensions": dimensions,
        "cohorts": corpus["cohorts"],
        "analysis_profile": profile,
        "profile_identity": group.get("profiles", {}).get(profile),
        "attained_depth": corpus.get("selected_depth"),
        "depth_status": corpus.get("depth_status"),
        "selection_exclusions": corpus["coverage"],
        "windows": {
            name: window_observations(
                [g for g in corpus["games"] if g["window"] == name], dimensions.get("variant", "")
            )
            for name in (("current", "prior") if filters.compare else ("current",))
        },
    }
