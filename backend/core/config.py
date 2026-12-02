from pathlib import Path

from platformdirs import user_data_path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 8765


def resolve_data_directory(override: Path | None) -> Path:
    directory = (override or user_data_path("ChessForge", appauthor=False)).resolve()
    if directory == PROJECT_ROOT or directory.is_relative_to(PROJECT_ROOT):
        raise ValueError("The data directory must be outside the ChessForge checkout.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory
