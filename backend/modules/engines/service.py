import asyncio
import logging
import re
import shutil
import tempfile
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from time import time
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from backend.core.restore_gate import RestoreGate
from backend.database.connection import write_transaction
from backend.modules.engines.analysis import Analysis, Fault
from backend.modules.engines.benchmark import (
    METHODOLOGY,
    RECOMMENDATION_POLICY,
    TOTAL_SEARCHES,
    BenchmarkJob,
    BenchmarkResult,
    Recommendation,
    fits,
    run_benchmark,
)
from backend.modules.engines.binary import extract, fingerprint, validate_uci
from backend.modules.engines.hardware import Hardware, detect_hardware
from backend.modules.engines.io import disk
from backend.modules.engines.platform import VARIANTS, Host, detect_host, system_paths
from backend.modules.engines.releases import TAG, EngineError, Release, Releases, version_key
from backend.modules.engines.resource_store import ResourceStore
from backend.modules.engines.resources import (
    ResolvedResources,
    ResourceValues,
    Settings,
    require_resource_headroom,
    resolve_resources,
)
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


class ResourceStatus(BaseModel):
    requested: Settings
    saved_custom: ResourceValues | None = None
    resolved: ResolvedResources | None = None
    error: Fault | None = None


class BenchmarkView(BaseModel):
    result: BenchmarkResult
    stale_reasons: list[str]
    selected_profile: str
    recommendation: Recommendation | None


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
        self.resource_store = ResourceStore(store.engine)
        self._recover_reinstall_orphans()
        self.configuring = False
        self.benchmark_job: BenchmarkJob | None = None
        self.benchmark_task: asyncio.Task[None] | None = None
        self.saving_benchmark = False
        self.epoch = 0
        self.job: Job | None = None
        self.task: asyncio.Task[None] | None = None

    def _recover_reinstall_orphans(self) -> None:
        """Resolve interrupted managed-install publication from SQLite fingerprints."""
        if not self.root.is_dir() or self.root.is_symlink():
            return
        try:
            with self.store.engine.connect() as connection:
                installations = self.store.all(connection)
        except SQLAlchemyError:
            logger.exception("Could not inspect managed Stockfish recovery directories")
            return

        expected: dict[Path, set[str]] = {}
        for item in installations:
            if item.origin != "managed":
                continue
            tag, variant = item.release_tag, item.variant
            if (
                tag is None
                or re.fullmatch(TAG, tag) is None
                or variant not in VARIANTS
                or item.path != f"{tag}/{variant}/stockfish"
            ):
                continue
            target = self.root / item.path
            if target.resolve() == target:
                expected.setdefault(target.parent, set()).add(item.sha256)

        for release in self.root.iterdir():
            if release.is_symlink() or not release.is_dir():
                continue
            candidates = [path for path in expected if path.parent == release]
            recoveries: dict[Path, list[Path]] = {}
            for recovery in release.glob(".recovery-*"):
                suffix = recovery.name.removeprefix(".recovery-")
                variant, separator, nonce = suffix.rpartition("--")
                try:
                    if (
                        re.fullmatch(r"[0-9a-f]{32}", nonce) is None
                        or (separator and variant not in VARIANTS)
                        or (not separator and len(candidates) != 1)
                        or not self._safe_recovery_contents(recovery)
                    ):
                        logger.warning("Leaving unsafe Stockfish recovery directory %s", recovery)
                        continue
                    digest = fingerprint(recovery / "stockfish")
                except (EngineError, OSError):
                    logger.warning("Could not validate Stockfish recovery directory %s", recovery)
                    continue
                matching = [
                    path
                    for path in candidates
                    if (not separator or path.name == variant) and digest in expected[path]
                ]
                if len(matching) != 1:
                    logger.warning(
                        "Leaving unrecognized or ambiguous Stockfish recovery %s", recovery
                    )
                    continue
                recoveries.setdefault(matching[0], []).append(recovery)

            for destination, copies in recoveries.items():
                if len(copies) != 1 or len(expected[destination]) != 1:
                    logger.warning("Leaving ambiguous Stockfish recoveries for %s", destination)
                    continue
                recovery = copies[0]
                try:
                    if destination.exists() or destination.is_symlink():
                        if not self._safe_recovery_contents(destination):
                            logger.warning(
                                "Leaving recovery beside unsafe destination %s", destination
                            )
                            continue
                        binary = destination / "stockfish"
                        if binary.exists() and fingerprint(binary) in expected[destination]:
                            if recovery.name.startswith(f".recovery-{destination.name}--"):
                                shutil.rmtree(recovery)
                            else:
                                logger.warning("Leaving legacy Stockfish recovery %s", recovery)
                            continue
                        shutil.rmtree(destination)
                    recovery.rename(destination)
                    logger.info("Recovered interrupted Stockfish installation at %s", destination)
                except (EngineError, OSError):
                    logger.exception("Could not recover Stockfish installation %s", recovery)

    @staticmethod
    def _safe_recovery_contents(directory: Path) -> bool:
        managed_files = {
            "stockfish",
            "Copying.txt",
            "AUTHORS",
            "README.md",
            "Source.txt",
            "CITATION.cff",
            "CONTRIBUTING.md",
            "Top CPU Contributors.txt",
        }
        return (
            not directory.is_symlink()
            and directory.is_dir()
            and all(
                entry.name in managed_files and not entry.is_symlink() and entry.is_file()
                for entry in directory.iterdir()
            )
        )

    def invalidate(self) -> None:
        # A restored backup supplies references, never authorization to execute them.
        self.epoch += 1
        self.benchmark_job = None
        with write_transaction(self.store.engine) as connection:
            connection.execute(self.store.installations.update().values(needs_validation=True))

    async def close(self) -> None:
        await self.cancel_benchmark()
        if self.benchmark_task is not None:
            await asyncio.gather(self.benchmark_task, return_exceptions=True)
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

    @property
    def operation_busy(self) -> bool:
        return bool(
            self.configuring
            or self.analysis.reservation is not None
            or (self.task is not None and not self.task.done())
            or (self.benchmark_task is not None and not self.benchmark_task.done())
        )

    def require_idle(self) -> None:
        if self.operation_busy or self.analysis.busy:
            raise EngineError("busy", "Another Stockfish operation is in progress.")

    @contextmanager
    def reserve_analysis(self) -> Iterator[object]:
        self.require_idle()
        owner = object()
        self.analysis.reservation = owner
        try:
            yield owner
        finally:
            self.analysis.reservation = None

    def analysis_resources(self) -> tuple[Settings, Hardware]:
        settings, _ = self.resource_store.settings()
        return settings, detect_hardware()

    async def resource_status(self) -> ResourceStatus:
        settings, saved_custom = await disk(self.resource_store.settings)
        hardware = await disk(detect_hardware)
        status = ResourceStatus(requested=settings, saved_custom=saved_custom)
        protocol = self.analysis.protocol
        if protocol is not None and protocol.initialized and not protocol.returncode.done():
            try:
                status.resolved = resolve_resources(settings, hardware, protocol.options)
            except EngineError as error:
                status.error = Fault(code=error.code, message=str(error))
        return status

    async def configure_resources(self, settings: Settings) -> ResourceStatus:
        self.require_idle()
        self.configuring = True
        try:
            await self.analysis.stop()
            resolved = None
            try:
                item, path = await disk(self.analysis_selection)
            except EngineError:
                if settings.profile == "custom":
                    raise
            else:
                hardware = await disk(detect_hardware)
                require_resource_headroom(hardware)
                protocol = await self.analysis.inspect(item, path)
                resolved = resolve_resources(settings, hardware, protocol.options)
            saved_custom = await disk(lambda: self.resource_store.save_settings(settings))
            return ResourceStatus(requested=settings, saved_custom=saved_custom, resolved=resolved)
        finally:
            self.configuring = False

    def begin_benchmark(self) -> BenchmarkJob:
        self._supported()
        self.require_idle()
        job = BenchmarkJob(id=uuid4(), total_searches=TOTAL_SEARCHES)
        self.benchmark_job = job
        self.benchmark_task = asyncio.create_task(self._benchmark(job))
        return job

    async def _benchmark(self, job: BenchmarkJob) -> None:
        try:
            async with self.gate.enter() as granted:
                if not granted:
                    raise EngineError("restore", "Backup restoration started before the benchmark.")
                await self.analysis.stop()
                result = await run_benchmark(job, self.analysis_selection)
                self.saving_benchmark = True
                await disk(lambda: self.resource_store.save_benchmark(result))
                job.status = "completed"
        except asyncio.CancelledError:
            job.status = "cancelled"
            raise
        except EngineError as error:
            job.status = "failed"
            job.error = Fault(code=error.code, message=str(error))
        except TimeoutError:
            job.status = "failed"
            job.error = Fault(
                code="benchmark_timeout", message="Stockfish benchmark exceeded its deadline."
            )
        except (OSError, SQLAlchemyError, RuntimeError):
            logger.exception("Could not complete the Stockfish benchmark")
            job.status = "failed"
            job.error = Fault(
                code="benchmark_failed", message="Could not complete the Stockfish benchmark."
            )
        finally:
            self.saving_benchmark = False

    async def cancel_benchmark(self) -> bool:
        task = self.benchmark_task
        if task is None or task.done() or self.saving_benchmark:
            return False
        job = self.benchmark_job
        if not task.cancelling():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if job is not None and job.status == "running":
            job.status = "cancelled"
        return True

    def benchmark_views(self, records: list[BenchmarkResult]) -> list[BenchmarkView]:
        if not records:
            return []
        hardware = detect_hardware()
        settings, _ = self.resource_store.settings()
        try:
            installation, _ = self.analysis_selection()
        except EngineError:
            installation = None
        views = []
        for record in records:
            reasons = []
            if installation is None or (installation.sha256, installation.name) != (
                record.engine.sha256,
                record.engine.name,
            ):
                reasons.append("engine")
            if hardware.fingerprint != record.hardware.fingerprint:
                reasons.append("hardware")
            if record.methodology_version != METHODOLOGY:
                reasons.append("methodology")
            recommendation = record.recommendation
            if record.recommendation_policy_version != RECOMMENDATION_POLICY:
                reasons.append("recommendation_policy")
            if reasons or (
                recommendation and not fits(record.profiles[recommendation.profile], hardware)
            ):
                recommendation = None
            views.append(
                BenchmarkView(
                    result=record,
                    stale_reasons=reasons,
                    selected_profile=settings.profile,
                    recommendation=recommendation,
                )
            )
        return views

    def begin(self, operation: Operation, perform: Callable[[Job, int], Awaitable[UUID]]) -> Job:
        self._supported()
        self.require_idle()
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
        displaced = destination.with_name(f".recovery-{destination.name}--{uuid4().hex}")
        destination.rename(displaced)
        try:
            payload.rename(destination)
        except BaseException:
            displaced.rename(destination)
            raise
        return destination, displaced
