from collections.abc import Callable
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine


def migration_config() -> Config:
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).with_name("migrations")).replace("%", "%%")
    )
    return config


def migrate_database(
    engine: Engine,
    database: Path,
    *,
    before_upgrade: Callable[[], object] | None = None,
    protect: bool = True,
    revision: str = "head",
) -> None:
    config = migration_config()
    expected = set(ScriptDirectory.from_config(config).get_revisions(revision))
    existing = database.exists()

    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        if set(context.get_current_heads()) == {item.revision for item in expected}:
            return

    if existing and protect:
        if before_upgrade is None:
            raise RuntimeError("An existing database requires a pre-update backup callback.")
        before_upgrade()

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
