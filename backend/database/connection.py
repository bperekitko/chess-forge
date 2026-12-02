import sqlite3
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.pool import ConnectionPoolEntry


def create_database_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"autocommit": False},
    )

    @event.listens_for(engine, "connect")
    def configure(connection: sqlite3.Connection, _record: ConnectionPoolEntry) -> None:
        # SQLite only applies these settings outside an active transaction.
        connection.autocommit = True
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
            result = cursor.execute("PRAGMA journal_mode = WAL").fetchone()
            if result != ("wal",):
                raise RuntimeError("SQLite could not enable WAL mode.")
        finally:
            cursor.close()
            connection.autocommit = False

    return engine
