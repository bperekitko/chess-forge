"""Versioned Stockfish workload and deterministic profile recommendation."""

import asyncio
from collections.abc import Callable, Iterable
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
    detect_hardware,
    sample_process,
    temperature,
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

METHODOLOGY = 1
RECOMMENDATION_POLICY = 1
POSITIONS = (
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
)
DEPTH = 16
MULTIPV = 1
REPETITIONS = 3
DEADLINE = 300
MIN_GAIN = 0.05
HIGH_COST_GAIN = 0.15
CPU_INCREASE_POINTS = 20
RSS_INCREASE_BYTES = 256 * MIB
TEMPERATURE_INCREASE_C = 8
HOT_C = 85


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


class Recommendation(BaseModel):
    profile: Preset
    explanation: str


Exclusion = Literal["resource_budget", "incomplete_measurements", "thermal_limit"]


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
            or sample.nps is None
            or sample.nps <= 0
            or sample.duration_seconds <= 0
            or sample.cpu_utilization_percent is None
            or sample.peak_engine_memory_bytes is None
        ):
            exclusions[profile] = "incomplete_measurements"
        elif not fits(sample, hardware):
            exclusions[profile] = "resource_budget"
        elif sample.cpu_temperature_c is not None and sample.cpu_temperature_c >= HOT_C:
            exclusions[profile] = "thermal_limit"
        else:
            eligible.append(profile)
    if not eligible:
        return None, exclusions
    chosen = baseline = eligible[0]
    for profile in eligible[1:]:
        current, candidate = profiles[chosen], profiles[profile]
        assert current.nps and candidate.nps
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
        gain = HIGH_COST_GAIN if high_cost else MIN_GAIN
        if candidate.duration_seconds < current.duration_seconds * (
            1 - gain
        ) and candidate.nps > current.nps * (1 + gain):
            chosen = profile
    measured = profiles[chosen]
    reference = profiles[baseline]
    assert measured.nps and reference.nps and measured.peak_engine_memory_bytes is not None
    assert measured.cpu_utilization_percent is not None
    if chosen == baseline:
        explanation = (
            f"{chosen.title()} is the lowest-resource eligible profile. "
            "Higher eligible profiles did not meet both measured improvement thresholds."
        )
    else:
        faster = 100 * (1 - measured.duration_seconds / reference.duration_seconds)
        throughput = 100 * (measured.nps / reference.nps - 1)
        explanation = (
            f"Compared with {baseline.title()}, median duration fell by {faster:.1f}% "
            f"and NPS rose by {throughput:.1f}%."
        )
    others = [profile for profile in eligible if profile != chosen]
    if others:
        other = min(others, key=lambda profile: profiles[profile].duration_seconds)
        comparison = profiles[other]
        assert comparison.nps is not None and comparison.peak_engine_memory_bytes is not None
        assert comparison.cpu_utilization_percent is not None
        rss_delta = (measured.peak_engine_memory_bytes - comparison.peak_engine_memory_bytes) / MIB
        explanation += (
            f" Compared with {other.title()}, {chosen.title()} used "
            f"{measured.cpu_utilization_percent - comparison.cpu_utilization_percent:+.1f} "
            f"CPU percentage points and "
            f"{rss_delta:+.1f} "
            f"MiB peak RSS, with {measured.duration_seconds - comparison.duration_seconds:+.3f} s "
            f"and {measured.nps - comparison.nps:+,.0f} NPS."
        )
    explanation += (
        f" Median duration {measured.duration_seconds:.3f} s, {measured.nps:,.0f} NPS, "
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


async def measure_profile(
    profile: Preset,
    job: BenchmarkJob,
    selected: tuple[Installation, Path],
    hardware: Hardware,
) -> Measurements:
    runner = Analysis()
    settings = Settings(profile=profile)
    results: list[Result] = []
    resolved: ResolvedResources | None = None
    cpu: list[float | None] = []
    memory: list[int | None] = []
    temperatures: list[float | None] = []
    peak_memory: int | None = None
    try:
        pid = None
        positions = [
            Position(fen=fen, limits=Limits(depth=DEPTH), multipv=MULTIPV) for fen in POSITIONS
        ]
        for repetition in range(REPETITIONS + 1):
            for position in positions:
                current = await asyncio.to_thread(detect_hardware)
                if current.fingerprint != hardware.fingerprint:
                    raise EngineError(
                        "hardware_changed", "Hardware availability changed during the benchmark."
                    )
                before = sample_process(pid) if pid is not None else None

                def resources(current: Hardware = current) -> tuple[Settings, Hardware]:
                    return settings, current

                result = await runner.run(position, lambda: selected, resources)
                if runner.transport is None:
                    raise EngineError("engine_terminated", "Stockfish exited during the benchmark.")
                search_pid = runner.transport.get_pid()
                if pid is not None and search_pid != pid:
                    raise EngineError(
                        "engine_restarted", "Stockfish restarted during a benchmark profile."
                    )
                pid = search_pid
                if resolved is not None and result.resources.effective != resolved.effective:
                    raise EngineError(
                        "resource_changed", "Effective resources changed during the benchmark."
                    )
                resolved = result.resources
                depth = result.lines[0].depth
                if depth is None or depth < DEPTH:
                    raise EngineError(
                        "benchmark_depth", "Stockfish did not reach the benchmark depth."
                    )
                job.completed_searches += 1
                if repetition == 0:
                    continue
                after = sample_process(pid)
                results.append(result)
                capacity = hardware.cpu_capacity
                cpu.append(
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
                if after.peak_memory_bytes is not None:
                    peak_memory = max(peak_memory or 0, after.peak_memory_bytes)
                memory.append(current.effective_ram_available_bytes)
                temperatures.append(await asyncio.to_thread(temperature))
        lines = [result.lines[0] for result in results]
        return Measurements(
            resources=results[0].resources,
            nps=optional_median(line.nps for line in lines),
            duration_seconds=median(result.duration_seconds for result in results),
            nodes=optional_median(line.nodes for line in lines),
            depth=optional_median(line.depth for line in lines),
            cpu_utilization_percent=optional_median(cpu),
            peak_engine_memory_bytes=peak_memory,
            available_memory_bytes=optional_median(memory),
            cpu_temperature_c=max(
                (value for value in temperatures if value is not None), default=None
            ),
        )
    finally:
        await runner.close()


async def run_benchmark(
    job: BenchmarkJob, selection: Callable[[], tuple[Installation, Path]]
) -> BenchmarkResult:
    async with asyncio.timeout(DEADLINE):
        selected = await disk(selection)
        hardware = await asyncio.to_thread(detect_hardware)
        profiles: dict[Preset, Measurements] = {}
        for profile in PRESETS:
            job.profile = profile
            profiles[profile] = await measure_profile(profile, job, selected, hardware)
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
            measured_at=int(time()),
            profiles=profiles,
            recommendation=recommendation,
            recommendation_exclusions=exclusions,
        )
