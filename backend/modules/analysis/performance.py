"""Fixed-size job measurements and empirical remaining-time ranges."""

from math import ceil, floor
from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from backend.modules.analysis.models import RunRequest, RunSpec, canonical_digest
from backend.modules.games.models import GameRecord, NonNegativeInt

POLL_SECONDS = 0.1
HISTORY_LIMIT = 12
Milliseconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Timing(GameRecord):
    model_config = ConfigDict(frozen=False)

    search_ms: Milliseconds = 0
    reuse_ms: Milliseconds = 0
    database_ms: Milliseconds = 0
    processing_ms: Milliseconds = 0
    cooling_ms: Milliseconds = 0
    cooling_intervals: NonNegativeInt = 0

    @property
    def active_ms(self) -> float:
        return self.search_ms + self.reuse_ms + self.database_ms + self.processing_ms


class PhaseTiming(Timing):
    steps: NonNegativeInt = 0
    hits: NonNegativeInt = 0
    lookups: NonNegativeInt = 0
    # Interrupted work is measured separately and excluded from rates.
    interrupted: Timing = Field(default_factory=Timing)

    def add(self, timing: Timing, *, hits: int, lookups: int) -> None:
        for field in Timing.model_fields:
            setattr(self, field, getattr(self, field) + getattr(timing, field))
        self.steps += 1
        self.hits += hits
        self.lookups += lookups

    def interrupt(self, timing: Timing) -> None:
        for field in Timing.model_fields:
            setattr(
                self.interrupted, field, getattr(self.interrupted, field) + getattr(timing, field)
            )


class Performance(GameRecord):
    model_config = ConfigDict(frozen=False)

    standard: PhaseTiming = Field(default_factory=PhaseTiming)
    critical: PhaseTiming = Field(default_factory=PhaseTiming)
    waiting_ms: NonNegativeInt = 0


class PhaseProgress(GameRecord):
    completed: NonNegativeInt = 0
    total: NonNegativeInt | None = None


class Progress(GameRecord):
    phase: Literal["standard", "critical", "finished"]
    standard: PhaseProgress
    critical: PhaseProgress | None = None


class TimeRange(GameRecord):
    low_ms: NonNegativeInt
    high_ms: NonNegativeInt

    def __add__(self, other: "TimeRange") -> "TimeRange":
        return TimeRange(low_ms=self.low_ms + other.low_ms, high_ms=self.high_ms + other.high_ms)


class Estimate(GameRecord):
    active: TimeRange | None = None
    elapsed: TimeRange | None = None


ZERO = TimeRange(low_ms=0, high_ms=0)


class Profile(GameRecord):
    standard_total: NonNegativeInt
    candidates: NonNegativeInt
    timing: Performance


def performance_key(spec: RunSpec, fresh: bool) -> str:
    settings = spec.model_dump(mode="json", include=set(RunRequest.model_fields) - {"game_id"})
    return canonical_digest({"version": 1, "settings": settings, "fresh": fresh})


def remaining(
    progress: Progress, timing: Performance, history: list[Profile], *, scheduled: bool
) -> Estimate:
    total = progress.standard.total
    if total is None:
        return Estimate()
    standard_left = total - progress.standard.completed
    critical = progress.critical
    units: list[tuple[int, PhaseTiming, list[tuple[PhaseTiming, int]]]] = [
        (
            standard_left,
            timing.standard,
            [(profile.timing.standard, profile.standard_total) for profile in history],
        )
    ]
    if critical is not None:
        if critical.total is None:
            units.append(
                (
                    total,
                    timing.critical,
                    [(profile.timing.critical, profile.standard_total) for profile in history],
                )
            )
        else:
            units.append(
                (
                    critical.total - critical.completed,
                    timing.critical,
                    [(profile.timing.critical, profile.candidates) for profile in history],
                )
            )
    active, elapsed = ZERO, ZERO
    for count, current, profiles in units:
        if not count:
            continue
        profiles = [(sample, n) for sample, n in profiles if sample.steps and n]
        # Once the current phase has several observations, favor runs with a similar
        # hit rate. Widen the range using the other profiles when the reuse mix is unknown.
        if current.lookups >= 3:
            rate = current.hits / current.lookups
            matched = [
                (sample, n)
                for sample, n in profiles
                if sample.lookups and abs(sample.hits / sample.lookups - rate) <= 0.25
            ]
            if len(matched) >= 2:
                profiles = matched
        if current is timing.standard and current.steps >= 5:
            profiles.append((current, current.steps))
        if len(profiles) < 2:
            return Estimate()
        active_rates = [sample.active_ms / n for sample, n in profiles]
        elapsed_rates = [
            (sample.active_ms + sample.cooling_ms + sample.steps * POLL_SECONDS * 1000) / n
            for sample, n in profiles
        ]
        active += _range(count, active_rates)
        elapsed += _range(count, elapsed_rates)
    return Estimate(active=active, elapsed=elapsed if scheduled else None)


def _range(count: int, rates: list[float]) -> TimeRange:
    return TimeRange(low_ms=floor(count * min(rates) * 0.8), high_ms=ceil(count * max(rates) * 1.2))
