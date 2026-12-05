import hashlib
import re
import shutil
import sqlite3
import stat
import struct
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, ValidationError

APP_VERSION = "0.1.0"
MAX_DATABASE = 1024**3
MAX_ARCHIVE = MAX_DATABASE + 1024**2
MANIFEST_LIMIT = 16 * 1024
DATABASE_ENTRY = "chessforge.sqlite3"
MANIFEST_ENTRY = "manifest.json"
BackupKind = Literal["daily", "weekly", "monthly", "pre-update", "pre-restore", "manual"]
Checksum = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class BackupError(ValueError):
    pass


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["chessforge-backup"] = "chessforge-backup"
    version: Literal[1] = 1
    id: UUID
    installation_id: UUID
    created_at: AwareDatetime
    type: BackupKind
    application_version: Annotated[str, StringConstraints(pattern=r"^\d{1,5}\.\d{1,5}\.\d{1,5}$")]
    schema_revision: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_]{1,64}$")]
    checksums: dict[str, Checksum]

    @property
    def filename(self) -> str:
        return f"chessforge-{self.type}-{self.id.hex}.zip"


def readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    connection.execute("PRAGMA trusted_schema = OFF")
    return connection


def copy_database(source: Path, destination: Path, *, standalone: bool = False) -> None:
    with closing(readonly(source)) as live, closing(sqlite3.connect(destination)) as output:
        live.backup(output)
        if standalone:
            output.execute("PRAGMA journal_mode = DELETE")


def check_database(path: Path) -> str:
    with closing(readonly(path)) as connection:
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise BackupError("SQLite integrity check failed.")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise BackupError("The database contains broken relationships.")
        version_table = connection.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name = 'alembic_version'"
        ).fetchone()
        if version_table is None:
            return "unversioned"
        revisions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        if len(revisions) != 1 or not isinstance(revisions[0][0], str):
            raise BackupError("The database does not identify a single schema revision.")
        return revisions[0][0]


def schema_signature(path: Path) -> list[tuple[str, str, str]]:
    def normalized_ddl(kind: str, ddl: str) -> str:
        value = re.sub(r"\s+", " ", ddl.strip())
        if kind != "table" or not value.upper().startswith("CREATE TABLE"):
            return value
        opening = value.find("(")
        if opening < 0 or not value.endswith(")"):
            return value
        clauses: list[str] = []
        start = opening + 1
        depth = 1
        for index in range(opening + 1, len(value) - 1):
            char = value[index]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 1:
                clauses.append(value[start:index].strip())
                start = index + 1
        clauses.append(value[start:-1].strip())
        table_constraints = ("CONSTRAINT ", "PRIMARY KEY ", "UNIQUE ", "FOREIGN KEY ", "CHECK ")
        columns = [
            clause for clause in clauses if not clause.upper().startswith(table_constraints)
        ]
        constraints = sorted(
            clause for clause in clauses if clause.upper().startswith(table_constraints)
        )
        return f"{value[:opening + 1]} {', '.join((*columns, *constraints))} )"

    with closing(readonly(path)) as connection:
        return [
            (kind, name, normalized_ddl(kind, ddl))
            for kind, name, ddl in connection.execute(
                "SELECT type, name, sql FROM sqlite_schema "
                "WHERE name NOT LIKE 'sqlite_%' AND sql IS NOT NULL ORDER BY type, name"
            )
        ]


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_archive(path: Path, database: Path, manifest: Manifest) -> None:
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_ENTRY, manifest.model_dump_json())
        archive.write(database, DATABASE_ENTRY)


def _manifest(archive: ZipFile) -> Manifest:
    entries = archive.infolist()
    if len(entries) != 2 or {entry.filename for entry in entries} != {
        MANIFEST_ENTRY,
        DATABASE_ENTRY,
    }:
        raise BackupError("The ZIP must contain only manifest.json and chessforge.sqlite3.")
    for entry in entries:
        mode = stat.S_IFMT(entry.external_attr >> 16)
        limit = MANIFEST_LIMIT if entry.filename == MANIFEST_ENTRY else MAX_DATABASE
        if entry.is_dir() or mode not in {0, stat.S_IFREG} or entry.flag_bits & 1:
            raise BackupError("The ZIP contains an unsafe or encrypted entry.")
        if entry.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
            raise BackupError("Unsupported ZIP compression method.")
        if not 0 < entry.file_size <= limit:
            raise BackupError("An archive entry is empty or exceeds the supported size.")
    data = archive.read(MANIFEST_ENTRY)
    manifest = Manifest.model_validate_json(data)
    if set(manifest.checksums) != {DATABASE_ENTRY}:
        raise BackupError("The manifest must include the database SHA-256 checksum.")
    return manifest


def _check_zip_directory(path: Path) -> None:
    size = path.stat().st_size
    if size > MAX_ARCHIVE:
        raise BackupError("The ZIP exceeds the supported size.")
    with path.open("rb") as stream:
        if stream.read(4) != b"PK\x03\x04":
            raise BackupError("The file is not a supported ZIP archive.")
        # Bound central-directory allocation before ZipFile opens untrusted input.
        end_size = min(size, 65_535 + 22)
        stream.seek(-end_size, 2)
        tail = stream.read(end_size)
    offset = tail.rfind(b"PK\x05\x06")
    if offset < 0 or len(tail) - offset < 22:
        raise BackupError("The ZIP directory is missing.")
    _, disk, directory_disk, on_disk, count, length, start, comment = struct.unpack_from(
        "<4s4H2LH", tail, offset
    )
    if (
        disk
        or directory_disk
        or on_disk != 2
        or count != 2
        or length > MANIFEST_LIMIT
        or start + length != size - end_size + offset
        or offset + 22 + comment != len(tail)
    ):
        raise BackupError("The ZIP directory is unsupported or incomplete.")


def read_archive(path: Path, destination: Path | None = None) -> Manifest:
    _check_zip_directory(path)
    try:
        with ZipFile(path) as archive:
            manifest = _manifest(archive)
            if destination is not None:
                with archive.open(DATABASE_ENTRY) as source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target, length=1024**2)
                if checksum(destination) != manifest.checksums[DATABASE_ENTRY]:
                    raise BackupError("The database SHA-256 checksum does not match the manifest.")
                if check_database(destination) != manifest.schema_revision:
                    raise BackupError("The database revision does not match the manifest.")
            return manifest
    except (
        BadZipFile,
        ValidationError,
        sqlite3.Error,
        NotImplementedError,
        RuntimeError,
        zlib.error,
        EOFError,
    ) as error:
        raise BackupError(f"Unable to validate the backup archive: {error}") from error


def new_manifest(
    database: Path, kind: BackupKind, now: datetime, installation: UUID, identity: UUID
) -> Manifest:
    return Manifest(
        id=identity,
        installation_id=installation,
        type=kind,
        created_at=now,
        application_version=APP_VERSION,
        schema_revision=check_database(database),
        checksums={DATABASE_ENTRY: checksum(database)},
    )
