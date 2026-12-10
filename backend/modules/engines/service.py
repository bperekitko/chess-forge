import asyncio
import logging
import re
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from time import time
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from backend.core.restore_gate import RestoreGate
from backend.database.connection import write_transaction
from backend.modules.engines.analysis import Analysis
from backend.modules.engines.binary import extract, fingerprint, validate_uci
from backend.modules.engines.platform import VARIANTS, Host, detect_host, system_paths
from backend.modules.engines.releases import TAG, EngineError, Release, Releases, version_key
from backend.modules.engines.store import EngineStore, Installation

logger = logging.getLogger(__name__)
Operation = Literal["select", "install", "rollback"]


class Candidate(BaseModel):
    path: str
    origin: str
    status: str
    detail: str | None = None
    installation: Installation | None = None


class Job(BaseModel):
    id: UUID
    operation: Operation
    status: Literal["running", "completed", "failed", "interrupted"] = "running"
    phase: str = "preparing"
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    code: str | None = None
    error: str | None = None
    installation_id: UUID | None = None
    started_at: int
    finished_at: int | None = None


class Status(BaseModel):
    host: Host
    selected: Candidate | None
    job: Job | None


class Update(BaseModel):
    release: Release
    selected_release: str | None
    update_available: bool | None


async def disk[T](function: Callable[[], T]) -> T:
    # Let staging or an admitted SQLite transaction finish before cancellation cleans it up.
    worker = asyncio.create_task(asyncio.to_thread(function))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        with suppress(Exception):
            await worker
        raise


def reported_version(name: str) -> str | None:
    match = re.fullmatch(r"Stockfish ([0-9]{1,3}(?:\.[0-9]{1,3}){0,2})", name, re.IGNORECASE)
    return match[1] if match else None


class Engines:
    def __init__(
        self, store: EngineStore, data: Path, gate: RestoreGate, releases: Releases
    ) -> None:
        self.store = store
        self.root = data.resolve() / "stockfish"
        self.gate = gate
        self.releases = releases
        self.host = detect_host()
        self.analysis = Analysis()
        self.epoch = 0
        self.job: Job | None = None
        self.task: asyncio.Task[None] | None = None

    def invalidate(self) -> None:
        # A restored backup supplies references, never authorization to execute them.
        self.epoch += 1
        with write_transaction(self.store.engine) as connection:
            connection.execute(self.store.installations.update().values(needs_validation=True))

    async def close(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        await self.analysis.close()
        await self.releases.http.aclose()

    def _supported(self) -> None:
        if not self.host.supported:
            raise EngineError(
                "incompatible", "Local Stockfish support is available on Ubuntu x86-64."
            )

    def _check_epoch(self, epoch: int) -> None:
        if epoch != self.epoch:
            raise EngineError("restore", "The database changed during this Stockfish operation.")

    def _managed_path(self, installation: Installation) -> Path:
        tag, variant = installation.release_tag, installation.variant
        if (
            tag is None
            or re.fullmatch(TAG, tag) is None
            or variant not in VARIANTS
            or installation.path != f"{tag}/{variant}/stockfish"
        ):
            raise EngineError("invalid", "Invalid managed Stockfish installation reference.")
        assert variant is not None
        if not self.host.supports(variant):
            raise EngineError(
                "incompatible", "The installed Stockfish variant requires other CPU features."
            )
        path = self.root / installation.path
        if path.resolve() != path:
            raise EngineError("invalid", "Managed Stockfish paths cannot be symbolic links.")
        return path

    def _path(self, installation: Installation) -> Path:
        if installation.origin == "managed":
            return self._managed_path(installation)
        path = Path(installation.path)
        if not path.is_absolute() or path.resolve() != path:
            raise EngineError("invalid", "The saved external executable path is no longer valid.")
        return path

    def _candidate(
        self, path: str, origin: str, installation: Installation | None = None
    ) -> Candidate:
        try:
            self._supported()
            path = str(self._path(installation) if installation else Path(path).resolve())
            digest = fingerprint(Path(path))
            if installation and digest != installation.sha256:
                raise EngineError(
                    "changed", "The executable differs from the previously validated binary."
                )
            status = (
                "available" if installation and not installation.needs_validation else "unvalidated"
            )
            return Candidate(path=path, origin=origin, status=status, installation=installation)
        except (OSError, RuntimeError):
            return Candidate(
                path=path,
                origin=origin,
                status="unavailable",
                detail="Could not resolve the Stockfish path.",
                installation=installation,
            )
        except EngineError as error:
            return Candidate(
                path=path,
                origin=origin,
                status=error.code,
                detail=str(error),
                installation=installation,
            )

    def status(self) -> Status:
        with self.store.engine.begin() as connection:
            selected = self.store.selected(connection)
        return Status(
            host=self.host,
            selected=self._candidate(selected.path, "selected", selected) if selected else None,
            job=self.job,
        )

    def discovery(self) -> list[Candidate]:
        with self.store.engine.begin() as connection:
            selected = self.store.selected(connection)
            records = self.store.all(connection)
        results = [self._candidate(selected.path, "selected", selected)] if selected else []
        results.extend(
            self._candidate(item.path, "managed", item)
            for item in records
            if item.origin == "managed" and (selected is None or item.id != selected.id)
        )
        seen = {item.path for item in results}
        if self.root.is_dir() and not self.root.is_symlink():
            recorded = {item.path for item in records if item.origin == "managed"}
            for path in sorted(self.root.glob("sf_*/*/stockfish")):
                if path.relative_to(self.root).as_posix() not in recorded:
                    results.append(
                        Candidate(
                            path=str(path),
                            origin="managed",
                            status="unregistered",
                            detail="Reinstall this release to verify and register its files.",
                        )
                    )
                    seen.add(str(path))
        for origin, path in system_paths():
            candidate = self._candidate(str(path), origin)
            if candidate.path not in seen:
                results.append(candidate)
                seen.add(candidate.path)
        return results

    async def update(self) -> Update:
        release = await self.releases.release(self.host)
        with self.store.engine.begin() as connection:
            selected = self.store.selected(connection)
        current = selected.release_version if selected else None
        return Update(
            release=release,
            selected_release=current,
            update_available=(
                version_key(release.version) > version_key(current)
                if release.asset is not None and current is not None
                else None
            ),
        )

    def analysis_selection(self) -> tuple[Installation, Path]:
        with self.store.engine.begin() as connection:
            selected = self.store.selected(connection)
        if selected is None:
            raise EngineError("missing", "Select a validated Stockfish installation first.")
        candidate = self._candidate(selected.path, "selected", selected)
        if candidate.status != "available":
            raise EngineError(
                candidate.status, candidate.detail or "Revalidate the selected Stockfish first."
            )
        return selected, Path(candidate.path)

    def begin(self, operation: Operation, perform: Callable[[Job, int], Awaitable[UUID]]) -> Job:
        self._supported()
        if self.task and not self.task.done():
            raise EngineError("busy", "Another Stockfish operation is in progress.")
        if self.analysis.busy:
            raise EngineError("busy", "Cancel or finish the active Stockfish analysis first.")
        job = Job(id=uuid4(), operation=operation, started_at=int(time()))
        self.job = job
        self.task = asyncio.create_task(self._run(job, self.epoch, perform))
        return job

    async def _run(
        self, job: Job, epoch: int, perform: Callable[[Job, int], Awaitable[UUID]]
    ) -> None:
        try:
            await self.analysis.stop()
            job.installation_id = await perform(job, epoch)
            job.status = "completed"
        except asyncio.CancelledError:
            job.status = "interrupted"
            job.code, job.error = (
                "shutdown",
                "Stockfish operation interrupted by application shutdown.",
            )
            raise
        except EngineError as error:
            job.status = "interrupted" if error.code == "restore" else "failed"
            job.code, job.error = error.code, str(error)
        except (OSError, SQLAlchemyError, RuntimeError):
            logger.exception("Could not complete the local Stockfish operation")
            job.status = "failed"
            job.code, job.error = "storage", "Could not complete the local Stockfish operation."
        finally:
            job.finished_at = int(time())

    async def _validate(
        self, path: Path, expected_digest: str | None = None
    ) -> tuple[dict[str, str], str]:
        digest = await disk(lambda: fingerprint(path))
        if expected_digest is not None and digest != expected_digest:
            raise EngineError(
                "changed", "The executable differs from the previously validated binary."
            )
        identity = await validate_uci(path)
        if await disk(lambda: fingerprint(path)) != digest:
            raise EngineError("changed", "The executable changed during UCI validation.")
        return identity, digest

    async def select(self, path: Path, job: Job, epoch: int) -> UUID:
        self._check_epoch(epoch)
        job.phase = "validating"
        if not path.is_absolute():
            raise EngineError("invalid", "Choose an absolute Stockfish executable path.")
        path = path.resolve()
        if path.is_relative_to(self.root) or path.is_relative_to(self.root.resolve()):
            raise EngineError(
                "invalid", "Use a managed installation ID for a ChessForge-managed executable."
            )
        identity, digest = await self._validate(path)
        return await self._activate(
            Installation(
                id=uuid4(),
                origin="external",
                path=str(path),
                sha256=digest,
                name=identity["name"],
                author=identity.get("author"),
                reported_version=reported_version(identity["name"]),
                validated_at=int(time()),
            ),
            job,
            epoch,
        )

    async def rollback(self, identity: UUID, job: Job, epoch: int) -> UUID:
        self._check_epoch(epoch)
        with self.store.engine.begin() as connection:
            item = self.store.by_id(connection, identity)
        if not item or item.origin != "managed":
            raise EngineError(
                "missing", "No previously validated managed installation has that ID."
            )
        job.phase = "validating"
        engine, _ = await self._validate(self._managed_path(item), item.sha256)
        if engine["name"] != item.name:
            raise EngineError("identity", "The executable's engine identity changed.")
        return await self._activate(
            item.model_copy(update={"validated_at": int(time()), "needs_validation": False}),
            job,
            epoch,
        )

    def _prepare_directory(self) -> None:
        if self.root.is_symlink():
            raise EngineError("invalid", "The Stockfish installation directory is a symbolic link.")
        self.root.mkdir(mode=0o700, exist_ok=True)
        for path in self.root.glob(".staging-*"):
            if not path.is_symlink() and path.is_dir():
                shutil.rmtree(path)

    async def install(self, tag: str, job: Job, epoch: int) -> UUID:
        job.phase = "checking_release"
        release = await self.releases.release(self.host, tag)
        self._check_epoch(epoch)
        asset = release.asset
        if asset is None:
            raise EngineError("incompatible", "This release has no supported binary for this host.")
        await disk(self._prepare_directory)
        with tempfile.TemporaryDirectory(prefix=".staging-", dir=self.root) as directory:
            archive = Path(directory) / "download"
            payload = Path(directory) / "validated"
            await disk(lambda: payload.mkdir(mode=0o700))
            job.phase, job.total_bytes = "downloading", asset.size
            await self.releases.download(
                asset, archive, lambda total: setattr(job, "downloaded_bytes", total)
            )
            self._check_epoch(epoch)
            job.phase = "extracting"
            path = await disk(lambda: extract(archive, payload, asset))
            job.phase = "validating"
            identity, digest = await self._validate(path)
            version = reported_version(identity["name"])
            if version is None or version_key(version) != version_key(release.version):
                raise EngineError(
                    "identity", "Stockfish did not report the expected official release version."
                )
            (payload / "Source.txt").write_text(release.source_url + "\n", encoding="utf-8")
            item = Installation(
                id=uuid4(),
                origin="managed",
                path=f"{tag}/{asset.variant}/stockfish",
                name=identity["name"],
                author=identity.get("author"),
                reported_version=version,
                release_tag=tag,
                release_version=release.version,
                variant=asset.variant,
                source_url=release.source_url,
                asset_sha256=asset.sha256,
                sha256=digest,
                installed_at=int(time()),
                validated_at=int(time()),
            )
            return await self._activate(item, job, epoch, payload)

    async def _activate(
        self, item: Installation, job: Job, epoch: int, payload: Path | None = None
    ) -> UUID:
        job.phase = "activating"
        async with self.gate.enter() as granted:
            if not granted or epoch != self.epoch:
                raise EngineError(
                    "restore", "The database changed during this Stockfish operation. Retry it."
                )
            return await disk(lambda: self._commit(item, payload))

    def _commit(self, item: Installation, payload: Path | None) -> UUID:
        placed: Path | None = None
        displaced: Path | None = None
        try:
            path = self._path(item)
            if payload is not None:
                placed, displaced = self._publish(path, item.sha256, payload)
            with write_transaction(self.store.engine) as connection:
                identity = self.store.activate(connection, item)
            if displaced is not None:
                shutil.rmtree(displaced, ignore_errors=True)
            return identity
        except BaseException:
            if placed is not None:
                shutil.rmtree(placed, ignore_errors=True)
            if displaced is not None and displaced.exists():
                displaced.rename(path.parent)
            raise

    def _publish(self, path: Path, sha256: str, payload: Path) -> tuple[Path | None, Path | None]:
        destination = path.parent
        destination.parent.mkdir(mode=0o700, exist_ok=True)
        if not destination.exists():
            payload.rename(destination)
            return destination, None
        if destination.is_symlink() or not destination.is_dir():
            raise EngineError("invalid", "Managed installation directory is not a safe directory.")
        try:
            matches = fingerprint(path) == sha256 and all(
                not (destination / notice.name).is_symlink()
                and (destination / notice.name).is_file()
                and (destination / notice.name).stat().st_size == notice.stat().st_size
                and (destination / notice.name).read_bytes() == notice.read_bytes()
                for notice in payload.iterdir()
                if notice.name != "stockfish"
            )
        except (OSError, EngineError):
            matches = False
        if matches:
            return None, None

        # Keep the prior directory recoverable until the DB selection commits.
        # This also repairs missing executables from partial/older installations.
        displaced = destination.with_name(f".recovery-{uuid4().hex}")
        destination.rename(displaced)
        try:
            payload.rename(destination)
        except BaseException:
            displaced.rename(destination)
            raise
        return destination, displaced
