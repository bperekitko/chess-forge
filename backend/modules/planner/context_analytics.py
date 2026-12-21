"""Privacy-limited projection of the existing local analytical reports."""

import json
from collections.abc import Callable
from typing import Any

from pydantic import JsonValue

from backend.modules.performance.cache import PerformanceCache
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.planner.interchange import AnalyticalProvenance, ExportedPerformance
from backend.modules.weakness.engine import observation_method


def export_analytics(
    cache: PerformanceCache, redact: Callable[[str], str]
) -> tuple[ExportedPerformance, AnalyticalProvenance]:
    filters = PerformanceFilters(dashboard=True)
    body, _ = cache.get_report(filters, coaching=True)
    performance = json.loads(body)
    selected = performance.get("current")
    source = performance.get("source_results", {}).get("current")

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
            {
                "status": performance["status"],
                "source_results": source,
                "selected_cohort_results": selected,
                "weakness_observations": performance.get("weakness_observations"),
            }
        ),
        AnalyticalProvenance(
            scope={
                "filters": performance["filters"],
                "period": performance["period"],
                "selection": "performance_dashboard",
            },
            selection_exclusions=performance["coverage"],
            cohorts=cohorts,
            selected_cohort=performance.get("selected_cohort"),
            selected_profile=performance["selected_profile"],
            attained_depth=performance.get("selected_depth"),
            performance_method={
                "version": performance["version"],
                **{
                    k: v
                    for k, v in performance["method"].items()
                    if k
                    not in (
                        "replicates",
                        "seed",
                        "generator",
                        "session_minutes",
                    )
                },
                "resampling": "not_computed",
            },
            weakness_method={
                **{k: v for k, v in observation_method().items() if k != "clock_units"},
                "screen": "stored_compatible_moves_and_source_outcomes",
            },
            verification_tiers=verification_tiers,
            limitations=[
                "All eligible source outcomes are descriptive. Engine, phase, time and weakness "
                "results are scoped to one automatically selected cohort, profile and depth slice.",
                "Clock debit analytics apply to the approved archived Chess.com Rapid 10+0 scope.",
                "Evidence coverage and support gates limit interpretation. Weakness observations "
                "are descriptive and do not establish causes or training priorities.",
                "The export contains descriptive estimates. It omits resampling intervals, "
                "adjusted clock contrasts, tactical replay and individual evidence.",
                "Engine options are omitted for privacy. Profile IDs identify the original "
                "configuration, including options.",
            ],
        ),
    )
