import os
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import RLock
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic.script import ScriptDirectory
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.core.config import PROJECT_ROOT
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database, migration_config
from backend.modules.analysis.queue import Queue
from backend.modules.analysis.revisions import validate_revision_ledger
from backend.modules.analysis.store import AnalysisStore
from backend.modules.backup.archive import (
    APP_VERSION,
    MAX_DATABASE,
    BackupError,
    BackupKind,
    Manifest,
    check_database,
    copy_database,
    new_manifest,
    read_archive,
    readonly,
    schema_signature,
    write_archive,
)
from backend.modules.games.store import GameStore

Retention = Annotated[int, Field(strict=True, ge=1, le=3650)]
AUTOMATIC: tuple[Literal["daily", "weekly", "monthly"], ...] = ("daily", "weekly", "monthly")
ERRORS = (BackupError, OSError, sqlite3.Error)
SAFE_PREVIEW_SECONDS = 900


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily: bool = True
    weekly: bool = True
    monthly: bool = True
    daily_keep: Retention = 7
    weekly_keep: Retention = 4
    monthly_keep: Retention = 12
    pre_update_keep: Retention = 3
    pre_restore_keep: Retention = 3

    def keep(self, kind: BackupKind) -> int | None:
        return {
            "daily": self.daily_keep,
            "weekly": self.weekly_keep,
            "monthly": self.monthly_keep,
            "pre-update": self.pre_update_keep,
            "pre-restore": self.pre_restore_keep,
            "manual": None,
        }[kind]


class Preferences(BaseModel):
    installation_id: UUID = Field(default_factory=uuid4)
    location: Path | None = None
    policy: Policy = Field(default_factory=Policy)
    periods: dict[str, str] = Field(default_factory=dict)
    installed_version: str | None = None
    last_success: Manifest | None = None


class BackupEntry(BaseModel):
    manifest: Manifest
    size_bytes: int


class BackupStatus(BaseModel):
    location: str
    used_bytes: int | None
    free_bytes: int | None
    latest_success: Manifest | None
    policy: Policy
    backups: list[BackupEntry]
    errors: dict[str, str]


class RestorePreview(BaseModel):
    token: UUID
    manifest: Manifest


@dataclass
class PendingRestore:
    preview: RestorePreview
    directory: TemporaryDirectory[str]
    database: Path
    expires_at: float


ArchiveFingerprint = tuple[int, int, int, int, int, int]
ValidationResult = tuple[ArchiveFingerprint, Manifest | str]


def period(kind: str, now: datetime) -> str:
    day = now.astimezone().date()
    if kind == "weekly":
        day -= timedelta(days=day.weekday())
    elif kind == "monthly":
        day = day.replace(day=1)
    return day.isoformat()


class BackupService:
    def __init__(
        self,
        database: Path,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.database = database
        self.default_location = database.parent / "backups"
        self.path = database.parent / "backup-settings.json"
        self.now = now
        self.lock = RLock()
        self.settings_error: str | None = None
        try:
            self.preferences = (
                Preferences.model_validate_json(self.path.read_bytes())
                if self.path.is_file()
                else Preferences()
            )
        except (OSError, ValidationError):
            self.preferences = Preferences()
            self.settings_error = (
                "Backup settings could not be read. Save the backup location and policy again."
            )
        self.errors: dict[str, str] = {}
        self.pending: PendingRestore | None = None
        self.archive_validation: dict[Path, ValidationResult] = {}

    @property
    def location(self) -> Path:
        return self.preferences.location or self.default_location

    def _save(self, preferences: Preferences) -> None:
        file = NamedTemporaryFile(dir=self.path.parent, delete=False)
        temporary = Path(file.name)
        try:
            with file:
                file.write(preferences.model_dump_json().encode())
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)
        self.preferences = preferences

    def installed(self) -> None:
        with self.lock:
            if self.settings_error is None and self.preferences.installed_version != APP_VERSION:
                self._save(self.preferences.model_copy(update={"installed_version": APP_VERSION}))

    def configure(self, location: str, policy: Policy) -> BackupStatus:
        with self.lock:
            chosen = Path(location).expanduser()
            if not chosen.is_absolute():
                raise BackupError("Enter an absolute path to an existing backup folder.")
            chosen = chosen.resolve()
            if chosen.is_relative_to(PROJECT_ROOT):
                raise BackupError("Choose a backup folder outside the ChessForge installation.")
            if chosen == self.default_location:
                chosen.mkdir(mode=0o700, exist_ok=True)
            with NamedTemporaryFile(dir=chosen):
                pass
            self._save(self.preferences.model_copy(update={"location": chosen, "policy": policy}))
            self.settings_error = None
            return self.status()

    @staticmethod
    def _fingerprint(path: Path) -> ArchiveFingerprint:
        info = path.stat(follow_symlinks=False)
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    def _verify_archive(self, path: Path, *, force: bool = False) -> Manifest:
        fingerprint = self._fingerprint(path)
        cached = self.archive_validation.get(path)
        if not force and cached is not None and cached[0] == fingerprint:
            if isinstance(cached[1], Manifest):
                return cached[1]
            raise BackupError(cached[1])
        try:
            with TemporaryDirectory(prefix=".verify-", dir=self.database.parent) as folder:
                manifest = read_archive(path, Path(folder) / "verified.sqlite3")
        except ERRORS as error:
            if self._fingerprint(path) == fingerprint:
                self.archive_validation[path] = (fingerprint, str(error))
            raise
        if self._fingerprint(path) != fingerprint:
            self.archive_validation.pop(path, None)
            raise BackupError("The backup archive changed during verification.")
        self.archive_validation[path] = (fingerprint, manifest)
        return manifest

    def _entries(self, *, verify_integrity: bool = False) -> tuple[list[BackupEntry], int]:
        entries = []
        ignored = 0
        if self.location == self.default_location and not self.location.exists():
            return [], ignored
        if not self.location.is_dir():
            raise BackupError("The configured backup folder is unavailable.")
        for path in self.location.iterdir():
            if not path.name.startswith("chessforge-") or path.suffix != ".zip":
                continue
            if path.is_symlink() or not path.is_file():
                continue
            try:
                manifest = self._verify_archive(path) if verify_integrity else read_archive(path)
                if manifest.filename == path.name:
                    entries.append(BackupEntry(manifest=manifest, size_bytes=path.stat().st_size))
                else:
                    ignored += 1
            except ERRORS:
                ignored += 1
        return sorted(entries, key=lambda item: item.manifest.created_at, reverse=True), ignored

    def status(self) -> BackupStatus:
        with self.lock:
            errors = self.errors.copy()
            if self.settings_error:
                errors["settings"] = self.settings_error
            try:
                if not self.location.is_dir() and self.location != self.default_location:
                    raise BackupError("The configured backup folder is unavailable.")
                entries, ignored = self._entries(verify_integrity=True)
                used: int | None = sum(item.size_bytes for item in entries)
                free: int | None = shutil.disk_usage(
                    self.location if self.location.is_dir() else self.database.parent
                ).free
                if ignored:
                    errors["archives"] = f"{ignored} unreadable or unrecognized backup archives."
            except ERRORS as error:
                entries, used, free = [], None, None
                errors["location"] = str(error)
            return BackupStatus(
                location=str(self.location),
                used_bytes=used,
                free_bytes=free,
                latest_success=self.preferences.last_success,
                policy=self.preferences.policy,
                backups=entries,
                errors=errors,
            )

    def create(self, kind: BackupKind) -> Manifest:
        with self.lock:
            try:
                manifest = self._create(kind)
                self.errors.pop(kind, None)
                try:
                    self._retain(manifest)
                    self.errors.pop(f"{kind} retention", None)
                except ERRORS as error:
                    self.errors[f"{kind} retention"] = str(error)
                return manifest
            except ERRORS as error:
                self.errors[kind] = str(error)
                raise

    def _create(self, kind: BackupKind) -> Manifest:
        if self.settings_error:
            raise BackupError(self.settings_error)
        if self.location == self.default_location:
            self.location.mkdir(mode=0o700, exist_ok=True)
        if not self.location.is_dir():
            raise BackupError("The configured backup folder is unavailable.")
        with TemporaryDirectory(prefix=".creating-", dir=self.location) as folder:
            stage = Path(folder)
            snapshot = stage / "snapshot.sqlite3"
            copy_database(self.database, snapshot, standalone=True)
            if snapshot.stat().st_size > MAX_DATABASE:
                raise BackupError("The database exceeds the supported backup size.")
            manifest = new_manifest(
                snapshot, kind, self.now(), self.preferences.installation_id, uuid4()
            )
            archive = stage / "backup.zip"
            write_archive(archive, snapshot, manifest)
            snapshot.unlink()
            read_archive(archive, snapshot)
            archive.chmod(0o600)
            with archive.open("rb+") as file:
                os.fsync(file.fileno())
            archive.replace(self.location / manifest.filename)

        periods = dict(self.preferences.periods)
        if kind in AUTOMATIC:
            periods[kind] = period(kind, manifest.created_at)
        self._save(
            self.preferences.model_copy(update={"periods": periods, "last_success": manifest})
        )
        return manifest

    def _retain(self, created: Manifest) -> None:
        keep = self.preferences.policy.keep(created.type)
        if keep is None:
            return
        entries, _ = self._entries()
        owned = [
            entry.manifest
            for entry in entries
            if entry.manifest.type == created.type
            and entry.manifest.id != created.id
            and entry.manifest.installation_id == self.preferences.installation_id
        ]
        for expired in owned[keep - 1 :]:
            path = self.location / expired.filename
            if not path.is_symlink() and self._verify_archive(path, force=True) == expired:
                path.unlink()

    def scheduled(self) -> None:
        with self.lock:
            if self.settings_error:
                return
            now = self.now()
            if self.pending is not None and self.pending.expires_at <= monotonic():
                self.close()
            try:
                entries, _ = self._entries()
            except ERRORS as error:
                self.errors["schedule"] = str(error)
                return
            self.errors.pop("schedule", None)
            for kind in AUTOMATIC:
                if not getattr(self.preferences.policy, kind):
                    continue
                current = period(kind, now)
                if self.preferences.periods.get(kind, "") >= current:
                    continue
                already_created = False
                for entry in entries:
                    manifest = entry.manifest
                    if (
                        manifest.type == kind
                        and manifest.installation_id == self.preferences.installation_id
                        and period(kind, manifest.created_at) == current
                    ):
                        try:
                            already_created = (
                                self._verify_archive(self.location / manifest.filename) == manifest
                            )
                        except ERRORS:
                            already_created = False
                        break
                if already_created:
                    continue
                try:
                    self.create(kind)
                except ERRORS:
                    # create records the individual failure for Settings and the next retry.
                    continue

    def listed(self, identity: UUID) -> Path:
        with self.lock:
            entries, _ = self._entries()
            for item in entries:
                if item.manifest.id == identity:
                    path = self.location / item.manifest.filename
                    if not path.is_symlink():
                        return path
            raise BackupError("The selected backup is unavailable.")

    def prepare(self, archive: Path, initialize: Callable[[sa.Engine], object]) -> RestorePreview:
        with self.lock:
            directory = TemporaryDirectory(prefix=".restore-", dir=self.database.parent)
            try:
                stage = Path(directory.name)
                restored = stage / "restored.sqlite3"
                manifest = read_archive(archive, restored)
                self._validate_compatibility(restored, manifest, stage)
                engine = create_database_engine(restored)
                try:
                    try:
                        migrate_database(engine, restored, protect=False)
                        initialize(engine)
                        analysis = AnalysisStore(GameStore(engine))
                        analysis.validate_snapshot()
                        Queue(analysis).validate_snapshot()
                    except ValueError as error:
                        raise BackupError("Stored analysis evidence is invalid.") from error
                finally:
                    engine.dispose()
                with closing(readonly(restored)) as connection:
                    try:
                        validate_revision_ledger(connection)
                    except ValueError as error:
                        raise BackupError(str(error)) from error
                check_database(restored)
                manifest_token = RestorePreview(token=uuid4(), manifest=manifest)
            except BaseException:
                directory.cleanup()
                raise
            self.close()
            self.pending = PendingRestore(
                manifest_token,
                directory,
                restored,
                monotonic() + SAFE_PREVIEW_SECONDS,
            )
            return manifest_token

    @staticmethod
    def _validate_compatibility(database: Path, manifest: Manifest, stage: Path) -> None:
        scripts = ScriptDirectory.from_config(migration_config())
        if not any(item.revision == manifest.schema_revision for item in scripts.walk_revisions()):
            raise BackupError("This database schema revision is newer or unsupported.")
        if tuple(map(int, manifest.application_version.split("."))) > tuple(
            map(int, APP_VERSION.split("."))
        ):
            raise BackupError("This backup was created by a newer version of ChessForge.")
        reference = stage / "reference.sqlite3"
        engine = create_database_engine(reference)
        try:
            migrate_database(engine, reference, protect=False, revision=manifest.schema_revision)
        finally:
            engine.dispose()
        if schema_signature(database) != schema_signature(reference):
            raise BackupError("The database structure does not match the declared release schema.")

    def restore(self, token: UUID, engine: sa.Engine) -> None:
        with self.lock:
            pending = self.pending
            if (
                pending is None
                or token != pending.preview.token
                or monotonic() >= pending.expires_at
            ):
                raise BackupError("The restore preview expired. Validate the backup again.")
            with closing(readonly(self.database)) as connection:
                unfinished = connection.execute(
                    "SELECT EXISTS(SELECT 1 FROM training_session WHERE status = 'in_progress')"
                ).fetchone()
            if unfinished and unfinished[0]:
                raise BackupError("Finish the current training session before restoring.")
            self.create("pre-restore")
            engine.dispose()
            copy_database(pending.database, self.database)
            self.close()

    def close(self) -> None:
        if self.pending is not None:
            pending, self.pending = self.pending, None
            try:
                pending.directory.cleanup()
            except OSError as error:
                self.errors["restore staging"] = str(error)

    def export(self, engine: sa.Engine) -> dict[str, object]:
        with engine.connect() as connection:
            # create_database_engine keeps sqlite3 autocommit disabled. The DBAPI
            # transaction spans reflection and every table read on this connection.
            with connection.begin():
                metadata = sa.MetaData()
                metadata.reflect(bind=connection)
                rows = {
                    name: [dict(row) for row in connection.execute(table.select()).mappings()]
                    for name, table in sorted(metadata.tables.items())
                    if name != "alembic_version"
                }
                return {
                    "format": "chessforge-data-export",
                    "version": 1,
                    "application_version": APP_VERSION,
                    "schema_revision": connection.scalar(
                        sa.text("SELECT version_num FROM alembic_version")
                    ),
                    "exported_at": self.now().isoformat(),
                    "tables": jsonable_encoder(rows),
                }
