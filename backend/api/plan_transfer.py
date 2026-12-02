import logging
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from backend.modules.planner.interchange import MAX_FILE_BYTES, InvalidDocument, parse_plan
from backend.modules.planner.models import Model, SavedPlan
from backend.modules.planner.rules import InvalidPlan, PlannerConflict
from backend.modules.planner.transfer import PlanTransfer, Preview

logger = logging.getLogger(__name__)


def local_transfer(request: Request, response: Response) -> Iterator[PlanTransfer]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.plan_transfer
    except InvalidDocument as error:
        raise HTTPException(422, [issue.model_dump() for issue in error.issues]) from None
    except InvalidPlan as error:
        raise HTTPException(422, [{"path": error.path or "/", "message": str(error)}]) from None
    except PlannerConflict as error:
        raise HTTPException(409, str(error)) from None
    except SQLAlchemyError:
        logger.exception("Could not access local training-plan interchange")
        raise HTTPException(503, "Unable to access local training-plan interchange.") from None


Transfer = Annotated[PlanTransfer, Depends(local_transfer)]


class Approval(Model):
    token: UUID
    confirmations: list[str] = Field(max_length=MAX_FILE_BYTES // 32)


def plan_transfer_router() -> APIRouter:
    router = APIRouter(prefix="/api/planner")

    @router.get("/training-context")
    def training_context(transfer: Transfer) -> Response:
        data = transfer.export_context()
        day = data.exported_at.date().isoformat()
        filename = f"chessforge-training-context-{day}.json"
        return Response(
            data.model_dump_json(by_alias=True, indent=2) + "\n",
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @router.post("/imports/preview")
    async def preview(request: Request, transfer: Transfer) -> Preview:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_FILE_BYTES:
                raise HTTPException(413, "Choose a JSON file of at most 1 MiB.")
            data.extend(chunk)
        return await run_in_threadpool(lambda: transfer.preview(parse_plan(bytes(data))))

    @router.post("/imports/commit", status_code=201)
    def commit(approval: Approval, transfer: Transfer) -> SavedPlan:
        return transfer.commit(approval.token, approval.confirmations)

    return router
