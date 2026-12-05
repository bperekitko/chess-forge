from pathlib import Path

from backend.modules.backup.archive import read_archive


def pre_update_snapshot(directory: Path) -> Path:
    (archive,) = (directory / "backups").glob("chessforge-pre-update-*.zip")
    snapshot = directory / "pre-update-test.sqlite3"
    read_archive(archive, snapshot)
    return snapshot
