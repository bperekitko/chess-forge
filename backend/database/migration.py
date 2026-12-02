import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine


def migrate_database(engine: Engine, database: Path) -> None:
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).with_name("migrations")).replace("%", "%%")
    )
    expected = set(ScriptDirectory.from_config(config).get_heads())
    existing = database.exists()

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        if set(context.get_current_heads()) == expected:
            return

    if existing:
        backup_directory = database.parent / "backups"
        backup_directory.mkdir(mode=0o700, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        snapshot = backup_directory / f"pre-migration-{timestamp}.sqlite3"
        with (
            closing(sqlite3.connect(database)) as source,
            closing(sqlite3.connect(snapshot)) as target,
        ):
            source.backup(target)

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
