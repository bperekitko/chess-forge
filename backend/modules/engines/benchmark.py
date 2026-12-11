"""Versioned Stockfish workload and deterministic profile recommendation."""

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from time import time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from backend.modules.engines.analysis import Analysis, Fault, Limits, Position, Result
from backend.modules.engines.hardware import (
    MIB,
    Hardware,
    ProcessSample,
    detect_hardware,
    sample_process,
    thermal_channels,
)
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError
from backend.modules.engines.resources import (
    PRESETS,
    SYSTEM_RESERVE_MIB,
    Preset,
    ResolvedResources,
    Settings,
    hash_budget,
)
from backend.modules.engines.store import Installation
from backend.modules.engines.thermal import ThermalMonitor, ThermalStatus

METHODOLOGY = 2
RECOMMENDATION_POLICY = 2
POSITIONS = (
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
)
DEPTH = 16
MULTIPV = 1
PROFILE_ORDERS: tuple[tuple[Preset, ...], ...] = (
    ("eco", "balanced", "maximum", "performance"),
    ("balanced", "performance", "eco", "maximum"),
    ("performance", "maximum", "balanced", "eco"),
    ("maximum", "eco", "performance", "balanced"),
)
REPETITIONS = len(PROFILE_ORDERS)
TOTAL_SEARCHES = sum(map(len, PROFILE_ORDERS)) * len(POSITIONS) * 2
DEADLINE = 300
MIN_GAIN = 0.05
HIGH_COST_GAIN = 0.15
CPU_INCREASE_POINTS = 20
RSS_INCREASE_BYTES = 256 * MIB
TEMPERATURE_INCREASE_C = 8
MAX_VARIABILITY_PERCENT = 20


class Measurements(BaseModel):
    resources: ResolvedResources
    nps: float | None
    duration_seconds: float
    nodes: float | None
    depth: float | None
    cpu_utilization_percent: float | None
    peak_engine_memory_bytes: int | None
    available_memory_bytes: float | None
    cpu_temperature_c: float | None
    thermal_warning: bool | None = None
    thermal_coverage_incomplete: bool | None = None
    duration_variability_percent: float | None = None


class Recommendation(BaseModel):
    profile: Preset
    explanation: str


Exclusion = Literal[
    "resource_budget",
    "incomplete_measurements",
    "thermal_limit",
    "thermal_warning",
    "thermal_coverage",
    "unstable_duration",
]


class BenchmarkResult(BaseModel):
    id: UUID
    engine: Installation
    hardware: Hardware
    methodology_version: int = METHODOLOGY
    recommendation_policy_version: int = RECOMMENDATION_POLICY
    depth: int
    multipv: int
    positions: tuple[str, ...]
    repetitions: int
    profile_orders: tuple[tuple[Preset, ...], ...] | None = None
    measured_at: int
    profiles: dict[Preset, Measurements]
    recommendation: Recommendation | None
    recommendation_exclusions: dict[Preset, Exclusion]


class BenchmarkJob(BaseModel):
    id: UUID
    status: Literal["running", "completed", "failed", "cancelled"] = "running"
    profile: Preset | None = None
    completed_searches: int = 0
    total_searches: int
    error: Fault | None = None
    thermal: ThermalStatus = ThermalStatus()
    cooling_down: bool = False


def fits(measured: Measurements, hardware: Hardware) -> bool:
    budget = hash_budget(hardware, measured.resources.effective.threads)
    return (
        budget is not None
        and hardware.effective_threads is not None
        and hardware.effective_ram_available_bytes is not None
        and measured.resources.effective.threads <= hardware.effective_threads
        and measured.resources.effective.hash_mib <= budget
        and measured.peak_engine_memory_bytes is not None
        and measured.peak_engine_memory_bytes + SYSTEM_RESERVE_MIB * MIB
        <= hardware.effective_ram_available_bytes
    )


def recommend(
    profiles: dict[Preset, Measurements], hardware: Hardware
) -> tuple[Recommendation | None, dict[Preset, Exclusion]]:
    eligible = []
    exclusions: dict[Preset, Exclusion] = {}
    for profile in PRESETS:
        sample = profiles.get(profile)
        if (
            sample is None
            or sample.duration_seconds <= 0
            or sample.depth != DEPTH
            or sample.duration_variability_percent is None
            or sample.cpu_utilization_percent is None
            or sample.peak_engine_memory_bytes is None
        ):
            exclusions[profile] = "incomplete_measurements"
        elif not fits(sample, hardware):
            exclusions[profile] = "resource_budget"
        elif sample.thermal_warning:
            exclusions[profile] = "thermal_warning"
        elif sample.thermal_coverage_incomplete:
            exclusions[profile] = "thermal_coverage"
        elif sample.duration_variability_percent > MAX_VARIABILITY_PERCENT:
            exclusions[profile] = "unstable_duration"
        else:
            eligible.append(profile)
    if not eligible:
        return None, exclusions
    chosen = baseline = eligible[0]
    for profile in eligible[1:]:
        current, candidate = profiles[chosen], profiles[profile]
        assert current.duration_variability_percent is not None
        assert candidate.duration_variability_percent is not None
        assert current.cpu_utilization_percent is not None
        assert candidate.cpu_utilization_percent is not None
        assert current.peak_engine_memory_bytes is not None
        assert candidate.peak_engine_memory_bytes is not None
        high_cost = (
            candidate.cpu_utilization_percent - current.cpu_utilization_percent
            > CPU_INCREASE_POINTS
            or candidate.peak_engine_memory_bytes - current.peak_engine_memory_bytes
            > RSS_INCREASE_BYTES
            or (
                current.cpu_temperature_c is not None
                and candidate.cpu_temperature_c is not None
                and candidate.cpu_temperature_c - current.cpu_temperature_c > TEMPERATURE_INCREASE_C
            )
        )
        gain = max(
            HIGH_COST_GAIN if high_cost else MIN_GAIN,
            (current.duration_variability_percent + candidate.duration_variability_percent) / 100,
        )
        if candidate.duration_seconds < current.duration_seconds * (1 - gain):
            chosen = profile
    measured = profiles[chosen]
    reference = profiles[baseline]
    assert measured.peak_engine_memory_bytes is not None
    assert measured.cpu_utilization_percent is not None
    if chosen == baseline:
        explanation = (
            f"{chosen.title()} is the lowest-resource eligible profile. "
            "Higher eligible profiles did not establish a large enough elapsed-time gain."
        )
    else:
        faster = 100 * (1 - measured.duration_seconds / reference.duration_seconds)
        explanation = (
            f"Compared with {baseline.title()}, median duration fell by {faster:.1f}% "
            f"at depth {DEPTH}."
        )
    others = [profile for profile in eligible if profile != chosen]
    if others:
        other = min(others, key=lambda profile: profiles[profile].duration_seconds)
        comparison = profiles[other]
        assert comparison.peak_engine_memory_bytes is not None
        assert comparison.cpu_utilization_percent is not None
        rss_delta = (measured.peak_engine_memory_bytes - comparison.peak_engine_memory_bytes) / MIB
        explanation += (
            f" Compared with {other.title()}, {chosen.title()} used "
            f"{measured.cpu_utilization_percent - comparison.cpu_utilization_percent:+.1f} "
            f"CPU percentage points and "
            f"{rss_delta:+.1f} "
            f"MiB peak RSS and {measured.duration_seconds - comparison.duration_seconds:+.3f} s "
            "median duration."
        )
        if measured.nps is not None and comparison.nps is not None:
            explanation += f" Median NPS differed by {measured.nps - comparison.nps:+,.0f}."
    explanation += (
        f" Median duration {measured.duration_seconds:.3f} s, "
        f"{measured.cpu_utilization_percent:.1f}% CPU, "
        f"{measured.peak_engine_memory_bytes / MIB:.1f} MiB peak RSS."
    )
    if measured.cpu_temperature_c is not None:
        explanation += f" Observed CPU temperature reached {measured.cpu_temperature_c:.1f} °C."
    else:
        explanation += " CPU temperature was unavailable for this profile."
    return Recommendation(profile=chosen, explanation=explanation), exclusions


def optional_median(values: Iterable[int | float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return median(known) if known else None


@dataclass
class SearchSample:
    result: Result
    cpu_percent: float | None
    available_memory: int | None
    peak_rss: int | None


@dataclass
class ProfileTrials:
    searches: list[SearchSample] = field(default_factory=list)
    peak_c: float | None = None
    warning: bool = False
    unavailable: bool = False

    def summarize(self) -> Measurements:
        lines = [sample.result.lines[0] for sample in self.searches]
        durations = [sample.result.duration_seconds for sample in self.searches]
        deviations = []
        # Every block measures the same positions once, in position order.
        for index in range(len(POSITIONS)):
            repeated = durations[index :: len(POSITIONS)]
            typical = median(repeated)
            if typical > 0:
                deviations.append(
                    100 * median(abs(value - typical) for value in repeated) / typical
                )
        return Measurements(
            resources=self.searches[0].result.resources,
            nps=optional_median(line.nps for line in lines),
            duration_seconds=median(durations),
            nodes=optional_median(line.nodes for line in lines),
            depth=optional_median(line.depth for line in lines),
            cpu_utilization_percent=optional_median(sample.cpu_percent for sample in self.searches),
            peak_engine_memory_bytes=max(
                (sample.peak_rss for sample in self.searches if sample.peak_rss is not None),
                default=None,
            ),
            available_memory_bytes=optional_median(
                sample.available_memory for sample in self.searches
            ),
            cpu_temperature_c=self.peak_c,
            thermal_warning=self.warning if self.peak_c is not None else None,
            thermal_coverage_incomplete=self.unavailable if self.peak_c is not None else None,
            duration_variability_percent=median(deviations)
            if len(deviations) == len(POSITIONS)
            else None,
        )


async def measure_block(
    profile: Preset,
    job: BenchmarkJob,
    selected: tuple[Installation, Path],
    hardware: Hardware,
    trials: ProfileTrials,
    thermal: ThermalMonitor,
) -> None:
    runner = Analysis()
    settings = Settings(profile=profile)
    resolved = trials.searches[0].result.resources if trials.searches else None
    try:
        pid: int | None = None
        positions = [
            Position(fen=fen, limits=Limits(depth=DEPTH), multipv=MULTIPV) for fen in POSITIONS
        ]
        for warmup in (True, False):
            for position in positions:
                current = await asyncio.to_thread(detect_hardware)
                if current.fingerprint != hardware.fingerprint:
                    raise EngineError(
                        "hardware_changed", "Hardware availability changed during the benchmark."
                    )
                before: ProcessSample | None = sample_process(pid) if pid is not None else None

                async def search(
                    position: Position = position,
                    current: Hardware = current,
                ) -> Result:
                    return await runner.run(position, lambda: selected, lambda: (settings, current))

                result = await thermal.guard(search)
                if runner.transport is None:
                    raise EngineError("engine_terminated", "Stockfish exited during the benchmark.")
                search_pid = runner.transport.get_pid()
                if pid is not None and search_pid != pid:
                    raise EngineError(
                        "engine_restarted", "Stockfish restarted during a benchmark block."
                    )
                pid = search_pid
                if resolved is not None and result.resources.effective != resolved.effective:
                    raise EngineError(
                        "resource_changed", "Effective resources changed during the benchmark."
                    )
                resolved = result.resources
                if result.lines[0].depth != DEPTH:
                    raise EngineError(
                        "benchmark_depth", "Stockfish returned a different search depth."
                    )
                job.completed_searches += 1
                if warmup:
                    continue
                after = sample_process(pid)
                capacity = hardware.cpu_capacity
                utilization: float | None = (
                    min(
                        100,
                        max(
                            0,
                            100
                            * (after.cpu_seconds - before.cpu_seconds)
                            / (result.duration_seconds * capacity),
                        ),
                    )
                    if before is not None
                    and before.cpu_seconds is not None
                    and after.cpu_seconds is not None
                    and capacity
                    and result.duration_seconds > 0
                    else None
                )
                trials.searches.append(
                    SearchSample(
                        result,
                        utilization,
                        current.effective_ram_available_bytes,
                        after.peak_memory_bytes,
                    )
                )
        if thermal.peak_c is not None:
            trials.peak_c = (
                max(trials.peak_c, thermal.peak_c) if trials.peak_c is not None else thermal.peak_c
            )
        trials.warning |= thermal.warning_observed
        trials.unavailable |= thermal.unavailable_observed
    finally:
        await runner.close()


async def run_benchmark(
    job: BenchmarkJob, selection: Callable[[], tuple[Installation, Path]]
) -> BenchmarkResult:
    async with asyncio.timeout(DEADLINE):
        selected = await disk(selection)
        hardware = await asyncio.to_thread(detect_hardware)
        channels = await disk(thermal_channels)
        trials = {profile: ProfileTrials() for profile in PRESETS}

        def publish(status: ThermalStatus) -> None:
            job.thermal = status

        for order in PROFILE_ORDERS:
            for profile in order:
                monitor = ThermalMonitor(channels, publish)
                if job.completed_searches:
                    job.cooling_down = True
                    try:
                        await monitor.cooldown()
                    finally:
                        job.cooling_down = False
                    monitor = ThermalMonitor(channels, publish)
                job.profile = profile
                await measure_block(profile, job, selected, hardware, trials[profile], monitor)
        profiles = {profile: trial.summarize() for profile, trial in trials.items()}
        if (await disk(selection))[0] != selected[0]:
            raise EngineError("changed", "The selected Stockfish changed during the benchmark.")
        if (await asyncio.to_thread(detect_hardware)).fingerprint != hardware.fingerprint:
            raise EngineError(
                "hardware_changed", "Hardware availability changed during the benchmark."
            )
        recommendation, exclusions = recommend(profiles, hardware)
        return BenchmarkResult(
            id=job.id,
            engine=selected[0],
            hardware=hardware,
            depth=DEPTH,
            multipv=MULTIPV,
            positions=POSITIONS,
            repetitions=REPETITIONS,
            profile_orders=PROFILE_ORDERS,
            measured_at=int(time()),
            profiles=profiles,
            recommendation=recommendation,
            recommendation_exclusions=exclusions,
        )
