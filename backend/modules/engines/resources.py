from typing import Annotated, Literal

import chess.engine
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.modules.engines.hardware import MIB, Hardware
from backend.modules.engines.releases import EngineError

Preset = Literal["eco", "balanced", "performance", "maximum"]
Profile = Literal["eco", "balanced", "performance", "maximum", "custom"]
PRESETS: dict[Preset, tuple[int, int]] = {
    "eco": (25, 128),
    "balanced": (50, 256),
    "performance": (75, 512),
    "maximum": (100, 1024),
}
Threads = Annotated[int, Field(ge=1, le=1024)]
HashMiB = Annotated[int, Field(ge=1, le=1048576)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    profile: Profile = "balanced"
    threads: Threads | None = None
    hash_mib: HashMiB | None = None

    @model_validator(mode="after")
    def custom_values(self) -> "Settings":
        if self.profile == "custom":
            if self.threads is None or self.hash_mib is None:
                raise ValueError("Custom requires threads and hash_mib.")
        elif self.threads is not None or self.hash_mib is not None:
            raise ValueError("Thread and Hash overrides require the Custom profile.")
        return self


class ResourceValues(BaseModel):
    threads: int
    hash_mib: int


class ResolvedResources(BaseModel):
    profile: Profile
    requested: ResourceValues
    effective: ResourceValues
    safe_hash_mib: int
    adjustments: list[str]


SYSTEM_RESERVE_MIB = 128
ENGINE_BASE_RESERVE_MIB = 256
ENGINE_THREAD_RESERVE_MIB = 48


def hash_budget(hardware: Hardware, threads: int) -> int | None:
    total, free = hardware.effective_ram_total_bytes, hardware.effective_ram_available_bytes
    if total is None or free is None:
        return None
    reserve = SYSTEM_RESERVE_MIB + ENGINE_BASE_RESERVE_MIB + ENGINE_THREAD_RESERVE_MIB * threads
    return min(total // 4, free // 2, max(0, free - reserve * MIB)) // MIB


def require_resource_headroom(hardware: Hardware) -> None:
    minimum_budget = hash_budget(hardware, 1)
    if hardware.effective_threads is None or minimum_budget is None:
        raise EngineError("hardware_unavailable", "Could not verify CPU and memory availability.")
    if minimum_budget < 1:
        raise EngineError("resource_budget", "Not enough available RAM for a Stockfish search.")


def bounded_option(
    options: chess.engine.UciOptionMap[chess.engine.Option],
    name: str,
    requested: int,
    ceiling: int,
    custom: bool,
) -> int:
    option = options.get(name)
    if option is None or option.type != "spin" or option.min is None or option.max is None:
        raise EngineError("resource_options", f"Stockfish does not advertise bounded {name}.")
    safe_min, safe_max = max(1, option.min), min(ceiling, option.max)
    if safe_min > safe_max:
        raise EngineError("resource_budget", f"No safe value is available for {name}.")
    if custom and not safe_min <= requested <= safe_max:
        raise EngineError(
            "unsafe_custom", f"{name} cannot be set safely. Allowed range: {safe_min}–{safe_max}."
        )
    return min(max(requested, safe_min), safe_max)


def resolve_resources(
    settings: Settings,
    hardware: Hardware,
    options: chess.engine.UciOptionMap[chess.engine.Option],
) -> ResolvedResources:
    require_resource_headroom(hardware)
    threads, free = hardware.effective_threads, hardware.effective_ram_available_bytes
    assert threads is not None and free is not None
    memory_threads = (
        free // MIB - SYSTEM_RESERVE_MIB - ENGINE_BASE_RESERVE_MIB - 1
    ) // ENGINE_THREAD_RESERVE_MIB
    if settings.profile == "custom":
        assert settings.threads is not None and settings.hash_mib is not None
        requested = ResourceValues(threads=settings.threads, hash_mib=settings.hash_mib)
    else:
        percentage, hash_mib = PRESETS[settings.profile]
        requested = ResourceValues(threads=max(1, threads * percentage // 100), hash_mib=hash_mib)
    custom = settings.profile == "custom"
    effective_threads = bounded_option(
        options, "Threads", requested.threads, min(threads, memory_threads), custom
    )
    budget = hash_budget(hardware, effective_threads)
    assert budget is not None
    effective = ResourceValues(
        threads=effective_threads,
        hash_mib=bounded_option(options, "Hash", requested.hash_mib, budget, custom),
    )
    return ResolvedResources(
        profile=settings.profile,
        requested=requested,
        effective=effective,
        safe_hash_mib=budget,
        adjustments=[
            name
            for name, old, new in (
                ("Threads", requested.threads, effective.threads),
                ("Hash", requested.hash_mib, effective.hash_mib),
            )
            if old != new
        ],
    )
