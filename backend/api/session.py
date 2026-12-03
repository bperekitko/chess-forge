import logging
from collections.abc import Iterator
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.planner.models import CalendarDate
from backend.modules.planner.rules import InvalidPlan, PlannerConflict
from backend.modules.session.models import Command, Session, StartSession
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

    @router.post("/{session_id}")
    def apply(session_id: UUID, command: Command, sessions: Sessions) -> Session:
        return sessions.apply(session_id, command)

    return router
