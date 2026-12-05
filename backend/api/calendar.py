from uuid import UUID

from fastapi import APIRouter

from backend.api.session import Sessions
from backend.modules.calendar.dashboard import Dashboard, dashboard
from backend.modules.calendar.models import (
    CalendarDay,
    CalendarPeriod,
    Change,
    Correction,
    ManualSession,
    Reschedule,
)
from backend.modules.calendar.service import TrainingCalendar
from backend.modules.planner.models import CalendarDate


def calendar_router() -> APIRouter:
    router = APIRouter(prefix="/api/planner/calendar")

    @router.get("")
    def period(start: CalendarDate, end: CalendarDate, sessions: Sessions) -> CalendarPeriod:
        calendar = TrainingCalendar(sessions)
        days = calendar.period(start, end)
        return CalendarPeriod(days=days, stats=calendar.stats(days))

    @router.get("/dashboard")
    def overview(sessions: Sessions) -> Dashboard:
        return dashboard(TrainingCalendar(sessions))

    @router.get("/{day}")
    def detail(day: CalendarDate, sessions: Sessions) -> CalendarDay:
        return TrainingCalendar(sessions).period(day, day, details=True)[0]

    @router.post("/{day}/manual", status_code=201)
    def record(day: CalendarDate, data: ManualSession, sessions: Sessions) -> Change:
        return TrainingCalendar(sessions).record(day, data)

    @router.post("/sessions/{session_id}/corrections", status_code=201)
    def correct(session_id: UUID, data: Correction, sessions: Sessions) -> Change:
        return TrainingCalendar(sessions).correct(session_id, data)

    @router.post("/{day}/reschedule", status_code=204)
    def reschedule(day: CalendarDate, data: Reschedule, sessions: Sessions) -> None:
        TrainingCalendar(sessions).reschedule(day, data)

    return router
