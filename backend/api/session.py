import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.planner.models import CalendarDate
from backend.modules.planner.rules import InvalidPlan, PlannerConflict
from backend.modules.session.bonus import (
    BonusMissions,
    BonusOptions,
    BonusPreview,
    GenerateBonus,
    StartBonus,
)
from backend.modules.session.models import Command, ExecutionRecord, Session, StartSession
from backend.modules.session.service import TrainingSessions

logger = logging.getLogger(__name__)


def local_sessions(request: Request, response: Response) -> Iterator[TrainingSessions]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.training_sessions
    except InvalidPlan as error:
        raise HTTPException(422, str(error)) from None
    except PlannerConflict as error:
        raise HTTPException(409, str(error)) from None
    except SQLAlchemyError:
        logger.exception("Could not access local training sessions")
        raise HTTPException(503, "Unable to access local training sessions.") from None


Sessions = Annotated[TrainingSessions, Depends(local_sessions)]


def session_router() -> APIRouter:
    router = APIRouter(prefix="/api/planner/sessions")

    @router.get("")
    def overview(sessions: Sessions, day: CalendarDate | None = None) -> Session | None:
        return sessions.overview(day or date.today())

    @router.post("")
    def start(data: StartSession, sessions: Sessions) -> Session:
        return sessions.start(data)

    @router.get("/bonus")
    def bonus_options(sessions: Sessions) -> BonusOptions:
        with sessions.engine.connect() as connection:
            return BonusMissions(sessions).options(connection, sessions.today())

    @router.post("/bonus/preview")
    def preview_bonus(data: GenerateBonus, sessions: Sessions) -> BonusPreview:
        return BonusMissions(sessions).generate(data)

    @router.post("/bonus")
    def start_bonus(data: StartBonus, sessions: Sessions) -> Session:
        return BonusMissions(sessions).start(data)

    @router.get("/{session_id}/presence")
    async def presence(session_id: UUID, sessions: Sessions) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            # Bound each stream so an open tab cannot delay graceful shutdown.
            for _ in range(2):
                await asyncio.to_thread(sessions.keep_alive, session_id)
                yield "retry: 300\ndata: tick\n\n"
                await asyncio.sleep(2)

        return StreamingResponse(
            events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    @router.put("/{session_id}/records/{exercise_id}", status_code=204)
    def save_record(
        session_id: UUID, exercise_id: UUID, record: ExecutionRecord, sessions: Sessions
    ) -> None:
        sessions.save_record(session_id, exercise_id, record)

    @router.delete("/{session_id}", status_code=204)
    def reset(session_id: UUID, sessions: Sessions) -> None:
        sessions.reset(session_id)

    @router.post("/{session_id}")
    def apply(session_id: UUID, command: Command, sessions: Sessions) -> Session:
        return sessions.apply(session_id, command)

    return router
