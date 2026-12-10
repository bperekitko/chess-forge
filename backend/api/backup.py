import sqlite3
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from anyio import open_file, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.core.restore_gate import RESTORE_PATH
from backend.modules.backup.archive import MAX_ARCHIVE, BackupError, Manifest
from backend.modules.backup.service import BackupService, BackupStatus, Policy, RestorePreview


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: Annotated[
        str, StringConstraints(min_length=1, max_length=4096, strip_whitespace=True)
    ]
    policy: Policy


class RestoreConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: UUID


def backups(request: Request, response: Response) -> Iterator[BackupService]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.backups
    except BackupError as error:
        raise HTTPException(422, str(error)) from None
    except (OSError, sqlite3.Error, sa.exc.SQLAlchemyError) as error:
        raise HTTPException(503, f"Backup storage or database operation failed: {error}") from None


Backups = Annotated[BackupService, Depends(backups)]


def backup_router(
    engine: sa.Engine,
    initialize: Callable[[sa.Engine], object],
    after_restore: Callable[[], None],
    stop_engine: Callable[[], Awaitable[None]],
) -> APIRouter:
    router = APIRouter()

    @router.get("/api/backups")
    def status(service: Backups) -> BackupStatus:
        return service.status()

    @router.put("/api/backups/settings")
    def configure(data: SettingsUpdate, service: Backups) -> BackupStatus:
        return service.configure(data.location, data.policy)

    @router.post("/api/backups", status_code=201)
    def create(service: Backups) -> Manifest:
        return service.create("manual")

    @router.post("/api/backups/{identity}/preview")
    def preview_listed(identity: UUID, service: Backups) -> RestorePreview:
        return service.prepare(service.listed(identity), initialize)

    @router.post("/api/backups/preview")
    async def preview_upload(request: Request, service: Backups) -> RestorePreview:
        length = request.headers.get("content-length")
        if length and length.isdecimal() and int(length) > MAX_ARCHIVE:
            raise HTTPException(413, "The ZIP exceeds the supported size.")
        with TemporaryDirectory(prefix=".upload-", dir=service.database.parent) as folder:
            archive = Path(folder) / "upload.zip"
            size = 0
            async with await open_file(archive, "wb") as target:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_ARCHIVE:
                        raise HTTPException(413, "The ZIP exceeds the supported size.")
                    await target.write(chunk)
            return await to_thread.run_sync(service.prepare, archive, initialize)

    @router.post(RESTORE_PATH, status_code=204)
    async def restore(data: RestoreConfirmation, service: Backups) -> None:
        await stop_engine()

        def apply() -> None:
            service.restore(data.token, engine)
            after_restore()

        await to_thread.run_sync(apply)

    @router.get("/api/backups/export")
    def export(service: Backups) -> JSONResponse:
        return JSONResponse(
            service.export(engine),
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": 'attachment; filename="chessforge-data-v1.json"',
            },
        )

    return router
