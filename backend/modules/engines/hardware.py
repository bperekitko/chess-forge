"""Read unprivileged Linux hardware and process measurements."""

import hashlib
import json
import os
import platform
import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel

MIB = 1024**2
PROC = Path("/proc")
SYS = Path("/sys")


def read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def integer(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def fields(text: str) -> dict[str, str]:
    return dict(
        (key.strip(), value.strip())
        for key, _, value in (line.partition(":") for line in text.splitlines() if ":" in line)
    )


def kib(value: str) -> int | None:
    pieces = value.split()
    number = integer(pieces[0]) if pieces else None
    return number * 1024 if number is not None and pieces[1:] == ["kB"] else None


def cpu_set(value: str) -> set[int]:
    result: set[int] = set()
    for part in value.split(","):
        first, _, last = part.partition("-")
        start, end = integer(first), integer(last or first)
        if start is not None and end is not None and 0 <= start <= end <= 1_048_575:
            result.update(range(start, end + 1))
    return result


def unescape(value: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def cgroups(proc: Path) -> dict[str, list[Path]]:
    memberships = {}
    for line in read(proc / "self/cgroup").splitlines():
        pieces = line.split(":", 2)
        if len(pieces) == 3:
            for controller in pieces[1].split(","):
                memberships[controller] = Path(pieces[2])
    groups: dict[str, list[Path]] = {}
    for line in read(proc / "self/mountinfo").splitlines():
        before, _, after = line.partition(" - ")
        mount, details = before.split(), after.split()
        if len(mount) < 5 or len(details) < 3 or details[0] not in {"cgroup", "cgroup2"}:
            continue
        root, target = (Path(unescape(value)) for value in mount[3:5])
        controllers = [""] if details[0] == "cgroup2" else details[2].split(",")
        for controller in controllers:
            member = memberships.get(controller)
            if member is None:
                continue
            # A cgroup namespace can report a path relative to the mounted hierarchy.
            relative = (
                member.relative_to(root) if member.is_relative_to(root) else member.relative_to("/")
            )
            path = target / relative
            groups.setdefault(controller, []).extend(
                parent for parent in (path, *path.parents) if parent.is_relative_to(target)
            )
    return groups


def cpu_quota(path: Path) -> Fraction | None:
    cpu_max = read(path / "cpu.max").split()
    if len(cpu_max) == 2:
        quota, period = map(integer, cpu_max)
    else:
        quota = integer(read(path / "cpu.cfs_quota_us"))
        period = integer(read(path / "cpu.cfs_period_us"))
    return Fraction(quota, period) if quota and quota > 0 and period and period > 0 else None


def limit(value: str) -> int | None:
    number = integer(value)
    return number if number is not None and 0 <= number < 2**60 else None


def minimum(*values: int | Fraction | None) -> int | Fraction | None:
    return min((value for value in values if value is not None), default=None)


def cpu_counters(path: Path = PROC / "stat") -> tuple[int, int] | None:
    line = read(path).partition("\n")[0].split()
    if len(line) < 5 or line[0] != "cpu":
        return None
    try:
        ticks = [int(value) for value in line[1:9]]
    except ValueError:
        return None
    idle = sum(ticks[3:5])
    return sum(ticks) - idle, sum(ticks)


def cpu_percent(before: tuple[int, int] | None, after: tuple[int, int] | None) -> float | None:
    if before is None or after is None:
        return None
    busy, total = after[0] - before[0], after[1] - before[1]
    return round(100 * busy / total, 2) if 0 <= busy <= total and total > 0 else None


def sensor_celsius(path: Path) -> float | None:
    value = integer(read(path))
    return value / 1000 if value is not None and -40000 <= value <= 150000 else None


@dataclass(frozen=True)
class ThermalChannel:
    path: Path
    name: str
    critical_c: float | None
    warning_c: float | None
    source: str


def thermal_channels(sys: Path = SYS) -> list[ThermalChannel]:
    channels = []
    for chip in sorted((sys / "class/hwmon").glob("hwmon*")):
        driver = read(chip / "name")
        if driver not in {"coretemp", "k10temp", "zenpower", "cpu_thermal"}:
            continue
        for path in sorted(chip.glob("temp*_input")):
            prefix = path.name.removesuffix("_input")
            label = read(chip / f"{prefix}_label")
            critical = sensor_celsius(chip / f"{prefix}_crit")
            # An AMD control value can have a model-specific offset. Use it only
            # with a matching hardware limit, or use the physical die channels.
            if (
                driver in {"k10temp", "zenpower"}
                and (label == "Tctl" or not label and prefix == "temp1")
                and critical is None
            ):
                continue
            channels.append(
                ThermalChannel(
                    path,
                    f"{driver}/{chip.name}/{label or prefix}",
                    critical,
                    sensor_celsius(chip / f"{prefix}_max"),
                    "hwmon_critical",
                )
            )
    # The x86 package zone can duplicate a hwmon package sensor without exposing its trip.
    zones = [
        (zone, read(zone / "type").lower())
        for zone in sorted((sys / "class/thermal").glob("thermal_zone*"))
    ]
    hwmon_packages = sum(
        channel.critical_c is not None
        and channel.name.startswith("coretemp/")
        and "/Package id " in channel.name
        and sensor_celsius(channel.path) is not None
        for channel in channels
    )
    x86_package_zones = sum(kind == "x86_pkg_temp" for _, kind in zones)
    for zone, kind in zones:
        if kind not in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal"}:
            continue
        trips: dict[str, list[float]] = {}
        for path in zone.glob("trip_point_*_type"):
            measured = sensor_celsius(path.with_name(path.name.removesuffix("_type") + "_temp"))
            if measured is not None:
                trips.setdefault(read(path), []).append(measured)
        critical = min(trips.get("critical", []), default=None)
        if kind == "x86_pkg_temp" and hwmon_packages >= x86_package_zones and critical is None:
            continue
        warning = min(trips.get("hot", []), default=None)
        channels.append(
            ThermalChannel(zone / "temp", f"{kind}/{zone.name}", critical, warning, "zone_critical")
        )
    return channels


def temperature(sys: Path = SYS) -> float | None:
    values = (sensor_celsius(channel.path) for channel in thermal_channels(sys))
    return max((value for value in values if value is not None), default=None)


class Hardware(BaseModel):
    cpu_model: str | None
    architecture: str | None
    physical_cores: int | None
    logical_threads: int | None
    affinity_threads: int | None
    effective_threads: int | None
    cpu_capacity: float | None
    ram_total_bytes: int | None
    ram_available_bytes: int | None
    effective_ram_total_bytes: int | None
    effective_ram_available_bytes: int | None
    ram_utilization_percent: float | None
    cpu_utilization_percent: float | None = None
    cpu_temperature_c: float | None
    fingerprint: str


def detect_hardware(proc: Path = PROC, sys: Path = SYS) -> Hardware:
    cpus = [fields(block) for block in read(proc / "cpuinfo").split("\n\n")]
    model = next((cpu["model name"] for cpu in cpus if cpu.get("model name")), None)
    topology = sys / "devices/system/cpu"
    online = cpu_set(read(topology / "online"))
    pairs = {(cpu.get("physical id"), cpu.get("core id")) for cpu in cpus}
    if not all(all(pair) for pair in pairs) and online:
        pairs = {
            (
                read(topology / f"cpu{cpu}/topology/physical_package_id"),
                read(topology / f"cpu{cpu}/topology/core_id"),
            )
            for cpu in online
        }
    physical = len(pairs) if pairs and all(all(pair) for pair in pairs) else None
    logical = len(online) or sum("processor" in cpu for cpu in cpus) or os.cpu_count()
    try:
        affinity = set(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        affinity = set()
    affinity_count = len(affinity) or None
    allowed = affinity or online or None
    groups = cgroups(proc)
    unified = groups.get("", [])
    for path in unified + groups.get("cpuset", []):
        cpuset = cpu_set(
            read(path / "cpuset.cpus.effective")
            or read(path / "cpuset.effective_cpus")
            or read(path / "cpuset.cpus")
        )
        if cpuset:
            allowed = allowed & cpuset if allowed is not None else cpuset
    capacity = minimum(
        len(allowed) if allowed is not None else logical,
        *(cpu_quota(path) for path in unified + groups.get("cpu", [])),
    )
    meminfo = fields(read(proc / "meminfo"))
    total, available = (kib(meminfo.get(key, "")) for key in ("MemTotal", "MemAvailable"))
    memory_total, memory_available = total, available
    unreadable_headroom = False
    for paths, max_name, current_name in (
        (unified, "memory.max", "memory.current"),
        (groups.get("memory", []), "memory.limit_in_bytes", "memory.usage_in_bytes"),
    ):
        for path in paths:
            maximum = limit(read(path / max_name))
            used = integer(read(path / current_name))
            if maximum is not None:
                memory_total = min(memory_total, maximum) if memory_total is not None else maximum
                if used is not None:
                    headroom = max(0, maximum - used)
                    memory_available = (
                        min(memory_available, headroom)
                        if memory_available is not None
                        else headroom
                    )
                else:
                    unreadable_headroom = True
    if unreadable_headroom:
        memory_available = None
    architecture = platform.machine() or None
    fingerprint = hashlib.sha256(
        json.dumps(
            [
                model,
                architecture,
                physical,
                logical,
                sorted(allowed) if allowed is not None else None,
                str(capacity),
                total,
                memory_total,
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    return Hardware(
        cpu_model=model,
        architecture=architecture,
        physical_cores=physical,
        logical_threads=logical,
        affinity_threads=affinity_count,
        effective_threads=max(1, int(capacity)) if capacity else None,
        cpu_capacity=float(capacity) if capacity is not None else None,
        ram_total_bytes=total,
        ram_available_bytes=available,
        effective_ram_total_bytes=memory_total,
        effective_ram_available_bytes=memory_available,
        ram_utilization_percent=round(100 * (total - available) / total, 2)
        if total and available is not None and available <= total
        else None,
        cpu_temperature_c=temperature(sys),
        fingerprint=fingerprint,
    )


@dataclass
class ProcessSample:
    cpu_seconds: float | None
    peak_memory_bytes: int | None


def sample_process(pid: int) -> ProcessSample:
    directory = PROC / str(pid)
    stat = read(directory / "stat").rpartition(")")[2].split()
    cpu_seconds = None
    if len(stat) > 12:
        user, system = integer(stat[11]), integer(stat[12])
        if user is not None and system is not None:
            cpu_seconds = (user + system) / os.sysconf("SC_CLK_TCK")
    return ProcessSample(cpu_seconds, kib(fields(read(directory / "status")).get("VmHWM", "")))
