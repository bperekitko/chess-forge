import argparse
import logging
import sqlite3
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from filelock import FileLock, Timeout

from backend.core.config import DEFAULT_PORT, LOOPBACK, PROJECT_ROOT, resolve_data_directory
from backend.modules.backup.service import BackupService


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ChessForge on the local loopback interface.")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--backup-before-update", action="store_true")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535.")
    frontend = PROJECT_ROOT / "frontend" / "dist"
    if not args.backup_before_update and not (frontend / "index.html").is_file():
        parser.error("Frontend build missing. Run bash scripts/install.sh first.")

    try:
        directory = resolve_data_directory(args.data_dir)
        with FileLock(directory / "instance.lock", timeout=0):
            if args.backup_before_update:
                database = directory / "chessforge.sqlite3"
                if database.is_file():
                    backup = BackupService(database).create("pre-update")
                    print(f"Verified Pre-Update backup: {backup.filename}")
                return 0
            return serve(directory, frontend, args.port)
    except Timeout:
        parser.exit(1, "ChessForge is already running with this data directory.\n")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"ChessForge could not start: {exc}\n")


def serve(directory: Path, frontend: Path, port: int) -> int:
    from backend.app import create_app

    log = RotatingFileHandler(
        directory / "chessforge.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    log.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(log)
    server_logger = logging.getLogger("uvicorn")
    try:
        config = uvicorn.Config(
            create_app(directory / "chessforge.sqlite3", port, frontend),
            host=LOOPBACK,
            port=port,
            proxy_headers=False,
            access_log=False,
            ws="none",
            timeout_graceful_shutdown=10,
        )
        server_logger.addHandler(log)
        server = uvicorn.Server(config)
        # Bind before lifespan startup so an occupied port fails before migrations.
        try:
            with config.bind_socket() as listener:
                server.run(sockets=[listener])
        except KeyboardInterrupt:
            return 0
        return 0 if server.started else 1
    finally:
        server_logger.removeHandler(log)
        root_logger.removeHandler(log)
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
