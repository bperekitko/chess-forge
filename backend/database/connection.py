import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from sqlalchemy import URL, Connection, Engine, create_engine, event
from sqlalchemy.pool import ConnectionPoolEntry


def create_database_engine(path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite", database=str(path)),
        connect_args={"autocommit": False},
        execution_options={"chessforge_write_lock": Lock()},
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


@contextmanager
def write_transaction(engine: Engine) -> Iterator[Connection]:
    # SQLite has one writer. Queue imports and training sessions before opening a transaction
    # so they cannot exhaust SQLite's busy timeout waiting for each other's batches.
    with engine.get_execution_options()["chessforge_write_lock"], engine.begin() as connection:
        yield connection
