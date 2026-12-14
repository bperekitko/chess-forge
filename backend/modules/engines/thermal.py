"""Application thermal guard for local engine workloads."""

import asyncio
from collections.abc import Callable, Coroutine
from time import monotonic
from typing import Any, Literal

from pydantic import BaseModel

from backend.modules.engines.hardware import ThermalChannel, sensor_celsius
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError

SAMPLE_SECONDS = 0.1
MIN_COOLDOWN_SECONDS = 1.0
MAX_COOLDOWN_SECONDS = 5.0
CRITICAL_MARGIN_C = 2.0
WARNING_MARGIN_C = 8.0
COOLDOWN_HYSTERESIS_C = 3.0
FALLBACK_STOP_C = 90.0
FALLBACK_WARNING_C = 80.0
ThermalLevel = Literal["unavailable", "normal", "warning", "critical"]


class ThermalStatus(BaseModel):
    level: ThermalLevel = "unavailable"
    sensor: str | None = None
    temperature_c: float | None = None
    warning_c: float | None = None
    stop_c: float | None = None
    source: str | None = None


def read_thermal(channels: list[ThermalChannel]) -> tuple[ThermalStatus, float | None]:
    candidates = []
    for channel in channels:
        value = sensor_celsius(channel.path)
        if value is None:
            continue
        critical = channel.critical_c
        # Ignore implausible trip data. The fallback is an application abort
        # policy, independent of the processor's physical protection limits.
        if critical is not None and 50 <= critical <= 125:
            stop = critical - CRITICAL_MARGIN_C
            warning = stop - WARNING_MARGIN_C
            source = channel.source
        else:
            stop, warning, source = FALLBACK_STOP_C, FALLBACK_WARNING_C, "fallback"
        if channel.warning_c is not None and 40 <= channel.warning_c < stop:
            warning = min(warning, channel.warning_c)
        level: ThermalLevel = (
            "critical" if value >= stop else "warning" if value >= warning else "normal"
        )
        candidates.append(
            ThermalStatus(
                level=level,
                sensor=channel.name,
                temperature_c=value,
                warning_c=warning,
                stop_c=stop,
                source=source,
            )
        )
    if not candidates:
        return ThermalStatus(), None
    priority = {"normal": 0, "warning": 1, "critical": 2}
    worst = max(
        candidates,
        key=lambda sample: (
            priority[sample.level],
            (sample.temperature_c or 0)
            - ((sample.warning_c if sample.level == "normal" else sample.stop_c) or 0),
        ),
    )
    peak = max(sample.temperature_c for sample in candidates if sample.temperature_c is not None)
    return worst, peak


class ThermalMonitor:
    def __init__(
        self, channels: list[ThermalChannel], publish: Callable[[ThermalStatus], None]
    ) -> None:
        self.channels = channels
        self.publish = publish
        self.peak_c: float | None = None
        self.warning_observed = False
        self.unavailable_observed = False

    async def sample(self) -> ThermalStatus:
        status, peak = await disk(lambda: read_thermal(self.channels))
        self.publish(status)
        if peak is not None:
            self.peak_c = peak if self.peak_c is None else max(self.peak_c, peak)
        self.warning_observed |= status.level == "warning"
        self.unavailable_observed |= status.level == "unavailable"
        if status.level == "critical":
            raise EngineError(
                "thermal_critical",
                f"Benchmark stopped at {status.temperature_c} °C on {status.sensor} "
                f"(application stop threshold {status.stop_c} °C, {status.source}).",
            )
        return status

    async def guard[T](self, operation: Callable[[], Coroutine[Any, Any, T]]) -> T:
        await self.sample()
        task = asyncio.create_task(operation())
        try:
            while not task.done():
                done, _ = await asyncio.wait({task}, timeout=SAMPLE_SECONDS)
                if not done:
                    await self.sample()
            result = task.result()
            await self.sample()
            return result
        finally:
            if not task.done():
                task.cancel()
                cleanup = asyncio.gather(task, return_exceptions=True)
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    await cleanup
                    raise

    async def cooldown(self) -> None:
        start = monotonic()
        await asyncio.sleep(MIN_COOLDOWN_SECONDS)
        while (await self.sample()).level == "warning":
            remaining = MAX_COOLDOWN_SECONDS - (monotonic() - start)
            if remaining <= 0:
                break
            await asyncio.sleep(min(SAMPLE_SECONDS, remaining))

    @staticmethod
    def needs_cooling(status: ThermalStatus, warm: bool) -> bool:
        if status.level == "warning":
            return True
        return (
            warm
            and status.temperature_c is not None
            and status.warning_c is not None
            and status.temperature_c > status.warning_c - COOLDOWN_HYSTERESIS_C
        )

    async def queue_cooldown(self) -> bool:
        """Cool once per dispatch. A warm CPU is sampled again during the guarded step."""
        deadline = monotonic() + MAX_COOLDOWN_SECONDS
        await asyncio.sleep(MIN_COOLDOWN_SECONDS)
        while self.needs_cooling(await self.sample(), warm=True):
            remaining = deadline - monotonic()
            if remaining <= 0:
                return True
            await asyncio.sleep(min(SAMPLE_SECONDS, remaining))
        return False
