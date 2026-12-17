"""Transactional revisions for consumers of game analytics inputs."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from sqlite3 import Connection, Row, connect

Scope = Callable[[Connection], str]


@dataclass(frozen=True)
class AnalyticsStamp:
    epoch: int
    signature: str
    revision: int = field(compare=False)


def committed_revision(db: Connection) -> int:
    return int(
        db.execute("SELECT revision FROM analytics_revision WHERE game_id = ''").fetchone()[0]
    )


def validate_revision_ledger(db: Connection) -> None:
    high_water = db.execute("SELECT revision FROM analytics_revision WHERE game_id = ''").fetchone()
    if high_water is None or type(high_water[0]) is not int or high_water[0] < 0:
        raise ValueError("The analytics revision counter is missing or invalid.")
    invalid = db.execute(
        """SELECT EXISTS (
               SELECT 1 FROM analytics_revision AS revision
               LEFT JOIN game ON game.id = revision.game_id
               WHERE revision.game_id <> ''
                 AND (game.id IS NULL OR typeof(revision.revision) <> 'integer'
                      OR revision.revision <= 0 OR revision.revision > ?)
           )""",
        (high_water[0],),
    ).fetchone()
    if invalid[0]:
        raise ValueError("A game analytics revision is invalid.")


def game_revision(db: Connection, game_id: str) -> int:
    row = db.execute(
        "SELECT revision FROM analytics_revision WHERE game_id = ?", (game_id,)
    ).fetchone()
    return int(row[0]) if row is not None else 0


def snapshot_stamp(db: Connection, scope: Scope, epoch: int) -> AnalyticsStamp:
    """Capture a scope inside the same read transaction as its report inputs."""
    return AnalyticsStamp(epoch, scope(db), committed_revision(db))


class AnalyticsRevisions:
    """Read the ledger from a retained connection without retaining a read transaction.

    The caller serializes access and closes this reader before a database restore.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.epoch = 0
        self._file: tuple[int, int] | None = None
        self._reader: Connection | None = None

    def reset(self) -> None:
        self.epoch += 1
        if self._reader is not None:
            self._reader.close()
            self._reader = None

    def observe(self, scope: Scope, previous: AnalyticsStamp | None = None) -> AnalyticsStamp:
        stat = self.path.stat()
        file = stat.st_dev, stat.st_ino
        if self._reader is None or self._file != file:
            self.reset()
            self._reader = connect(
                self.path.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False
            )
            self._reader.row_factory = Row
            self._file = file
        db = self._reader
        db.execute("BEGIN")
        try:
            revision = committed_revision(db)
            if (
                previous is not None
                and previous.epoch == self.epoch
                and previous.revision == revision
            ):
                return previous
            return AnalyticsStamp(self.epoch, scope(db), revision)
        finally:
            db.rollback()
