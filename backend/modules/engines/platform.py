import os
import platform
from pathlib import Path

from pydantic import BaseModel

# Linux exposes OS-enabled AVX flags. Intersect logical CPU flags before using them.
SSE41 = frozenset({"sse2", "ssse3", "sse4_1", "popcnt"})
AVX2 = SSE41 | {"avx", "avx2", "bmi1"}
VARIANTS = {
    "x86-64-universal": frozenset(),
    "x86-64-avx2": AVX2,
    "x86-64-bmi2": AVX2 | {"bmi2"},
    "x86-64-sse41-popcnt": SSE41,
    "x86-64": frozenset(),
}


class Host(BaseModel):
    system: str
    distribution: str | None
    architecture: str
    cpu_features: list[str]
    supported: bool

    def supports(self, variant: str) -> bool:
        required = VARIANTS.get(variant)
        return self.supported and required is not None and required.issubset(self.cpu_features)


def detect_host() -> Host:
    system = platform.system()
    architecture = platform.machine().lower()
    distribution = None
    features: set[str] = set()
    if system == "Linux":
        try:
            distribution = platform.freedesktop_os_release().get("ID")
        except OSError:
            pass
        try:
            with Path("/proc/cpuinfo").open() as source:
                flags = [
                    set(line.split(":", 1)[1].split())
                    for line in source
                    if line.partition(":")[0].strip() == "flags"
                ]
            if flags:
                features = set.intersection(*flags)
        except OSError:
            pass
    return Host(
        system=system,
        distribution=distribution,
        architecture=architecture,
        cpu_features=sorted(features),
        supported=system == "Linux" and distribution == "ubuntu" and architecture == "x86_64",
    )


def system_paths() -> list[tuple[str, Path]]:
    # Ignore relative PATH entries, including the implicit current directory.
    path_entries = (
        ("path", directory / "stockfish")
        for entry in os.get_exec_path()
        if (directory := Path(entry)).is_absolute()
    )
    conventional = (
        ("system", Path(value))
        for value in ("/usr/games/stockfish", "/usr/local/bin/stockfish", "/usr/bin/stockfish")
    )
    return [(origin, path) for origin, path in (*path_entries, *conventional) if path.exists()]
