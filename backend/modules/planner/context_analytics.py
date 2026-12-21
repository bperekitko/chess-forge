"""Privacy-limited projection of the existing local analytical reports."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import JsonValue
from pydantic_core import to_jsonable_python

from backend.modules.performance.corpus import PerformanceFilters, read_corpus
from backend.modules.performance.report import performance_report
from backend.modules.planner.interchange import AnalyticalProvenance, ExportedPerformance
from backend.modules.weakness.engine import describe_observations


def export_analytics(
    database: Path, redact: Callable[[str], str]
) -> tuple[ExportedPerformance, AnalyticalProvenance]:
    filters = PerformanceFilters(dashboard=True)
    corpus = read_corpus(database, filters, include_observation_inputs=True)
    performance = performance_report(corpus, filters)
    observation = describe_observations(corpus, filters)
    selected = performance.get("current")
    source = performance.get("source_results", {}).get("current")
    weakness = observation["windows"]["current"] if selected is not None else None
    selected_games = {game["id"]: game for game in corpus["games"]}
    evidence = []
    for game in corpus.get("source_games", []):
        analysis = selected_games.get(game["id"])
        run = analysis["run"] if analysis is not None else None
        evidence.append(
            {
                "game_id": game["id"],
                "source_id": game["source"],
                "cohort_id": game["cohort"],
                "played_on": game["date"],
                "color": game["color"],
                "result": game["result"],
                "run_id": run["id"] if run else None,
                "analysis_exclusion": analysis["analysis_exclusion"]
                if analysis is not None
                else "outside_selected_cohort",
                "positions": [
                    {"position_id": position_id, "position_index": index}
                    for index, position_id in (run["standard_inventory"] if run else [])
                ],
            }
        )

    cohorts: dict[str, Any] = {}
    for key, group in performance["cohorts"].items():
        dimensions = dict(group["dimensions"])
        for field in ("control", "category", "variant"):
            if isinstance(dimensions[field], str):
                dimensions[field] = redact(dimensions[field])
        profiles = {}
        for profile_id, profile in group["profiles"].items():
            identity = profile["identity"]
            profiles[profile_id] = {
                "games": profile["games"],
                "attained_depths": profile.get("attained_depths"),
                "engine_name": redact(identity[0]),
                "engine_version": redact(identity[1]),
                "engine_sha256": identity[2],
                "methodology_version": redact(identity[3]),
                "evaluation_version": redact(identity[4]),
                "classification_version": redact(identity[5]),
                "configuration": {name: identity[6][name] for name in ("threads", "hash_mib")},
                "search": identity[7],
                "search_protocol": identity[8],
            }
        cohorts[key] = {
            "dimensions": dimensions,
            "population": group["population"],
            "profiles": profiles,
        }

    verification_tiers: dict[str, JsonValue] = {}
    for key, tier in performance.get("verification_tiers", {}).items():
        verification_tiers[key] = {
            **tier,
            "configuration": {
                name: tier["configuration"][name] for name in ("threads", "hash_mib")
            },
        }

    return (
        ExportedPerformance.model_validate(
            to_jsonable_python(
                {
                    "status": performance["status"],
                    "source_results": {k: v for k, v in source.items() if k != "games"}
                    if source is not None
                    else None,
                    "selected_cohort_results": {
                        k: v
                        for k, v in selected.items()
                        if k not in ("games", "concentration_boundary")
                    }
                    if selected is not None
                    else None,
                    "weakness_observations": {
                        k: weakness[k] for k in ("coverage", "metrics", "observations")
                    }
                    if weakness is not None
                    else None,
                    "evidence": evidence,
                }
            )
        ),
        AnalyticalProvenance(
            scope={
                "filters": performance["filters"],
                "period": performance["period"],
                "selection": "performance_dashboard",
            },
            selection_exclusions=performance["coverage"],
            cohorts=cohorts,
            selected_cohort=corpus.get("selected_cohort"),
            selected_profile=performance["selected_profile"],
            attained_depth=corpus.get("selected_depth"),
            performance_method={
                "version": performance["version"],
                **performance["method"],
            },
            weakness_method={
                key: observation[key]
                for key in (
                    "version",
                    "methodology",
                    "expectation_scale",
                    "versions",
                    "thresholds",
                    "clock_units",
                    "standard_loss_screen_pp",
                    "floors",
                )
            },
            verification_tiers=verification_tiers,
            limitations=[
                "All eligible source outcomes are descriptive. Engine, phase, time and weakness "
                "results are scoped to one automatically selected cohort, profile and depth slice.",
                "Clock debit analytics apply to the approved archived Chess.com Rapid 10+0 scope.",
                "Evidence coverage and support gates limit interpretation. Weakness observations "
                "are descriptive and do not establish causes or training priorities.",
                "Engine options are omitted for privacy. Profile IDs identify the original "
                "configuration, including options.",
            ],
        ),
    )
