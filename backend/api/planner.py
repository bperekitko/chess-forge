import logging
from collections.abc import Iterator
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.planner.models import (
    CalendarDate,
    ExerciseDefinition,
    PlanEdit,
    PlannerContext,
    SavedPlan,
    Template,
    TemplateEdit,
    TodayMission,
    TrainingPlan,
)
from backend.modules.planner.rules import InvalidPlan, PlannerConflict, PlannerNotFound
from backend.modules.planner.service import TrainingPlanner

logger = logging.getLogger(__name__)


def local_planner(request: Request, response: Response) -> Iterator[TrainingPlanner]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.training_planner
    except InvalidPlan as error:
        raise HTTPException(422, str(error)) from None
    except PlannerConflict as error:
        raise HTTPException(409, str(error)) from None
    except PlannerNotFound as error:
        raise HTTPException(404, str(error)) from None
    except SQLAlchemyError:
        logger.exception("Could not access the local Training Planner")
        raise HTTPException(503, "Unable to access the local Training Planner.") from None


Planner = Annotated[TrainingPlanner, Depends(local_planner)]


def planner_router() -> APIRouter:
    router = APIRouter(prefix="/api/planner")

    @router.get("/context")
    def context(planner: Planner) -> PlannerContext:
        return planner.context()

    @router.get("/today")
    def today(planner: Planner, day: CalendarDate | None = None) -> TodayMission:
        return planner.today(day or date.today())

    @router.get("/plans")
    def plans(planner: Planner) -> list[SavedPlan]:
        return planner.list_plans()

    @router.post("/plans", status_code=201)
    def create_plan(data: TrainingPlan, planner: Planner) -> SavedPlan:
        return planner.save(data)

    @router.put("/plans/{plan_id}")
    def update_plan(plan_id: UUID, data: PlanEdit, planner: Planner) -> SavedPlan:
        return planner.save(data, plan_id)

    @router.get("/templates")
    def templates(planner: Planner) -> list[Template]:
        return planner.templates()

    @router.post("/templates", status_code=201)
    def create_template(data: ExerciseDefinition, planner: Planner) -> Template:
        return planner.save_template(data)

    @router.put("/templates/{template_id}")
    def update_template(template_id: UUID, data: TemplateEdit, planner: Planner) -> Template:
        return planner.save_template(data, template_id)

    @router.post("/templates/{template_id}/archive", status_code=204)
    def archive_template(
        template_id: UUID, revision: Annotated[int, Query(ge=1)], planner: Planner
    ) -> None:
        planner.archive_template(template_id, revision)

    return router
