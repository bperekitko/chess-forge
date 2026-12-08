import logging
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from backend.modules.games.pgn_import import (
    Confirmation,
    ImportConflict,
    ImportResult,
    InputError,
    PGNImport,
    Preview,
    PreviewRequest,
)

MAX_REQUEST_BYTES = 3 * 1024**2
logger = logging.getLogger(__name__)


def local_import(request: Request, response: Response) -> Iterator[PGNImport]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.pgn_import
    except InputError as error:
        raise HTTPException(422, str(error)) from None
    except ImportConflict as error:
        raise HTTPException(409, str(error)) from None
    except SQLAlchemyError:
        logger.exception("Could not access local PGN import storage")
        raise HTTPException(503, "Unable to access local PGN import storage.") from None


Importer = Annotated[PGNImport, Depends(local_import)]


def pgn_import_router() -> APIRouter:
    router = APIRouter(prefix="/api/games/imports/pgn")

    @router.post("/preview")
    async def preview(request: Request, importer: Importer) -> Preview:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise HTTPException(415, "Expected application/json.")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_REQUEST_BYTES:
                raise HTTPException(413, "PGN preview request exceeds 3 MiB.")
            body.extend(chunk)
        try:
            data = PreviewRequest.model_validate_json(body)
        except ValidationError as error:
            raise HTTPException(
                422, error.errors(include_input=False, include_context=False, include_url=False)
            ) from None
        return await run_in_threadpool(importer.preview, data)

    @router.post("/{token}/confirm")
    def confirm(token: UUID, approval: Confirmation, importer: Importer) -> ImportResult:
        return importer.confirm(token, approval)

    @router.delete("/{token}", status_code=204)
    def cancel(token: UUID, importer: Importer) -> None:
        importer.cancel(token)

    return router
