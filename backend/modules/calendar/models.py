from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from backend.modules.planner.models import CalendarDate, DailyMission, Minutes, Model
from backend.modules.session.models import ExecutionStatus, ExerciseRecord, Session

Activity = Literal["completed", "partial", "missed", "planned", "rest"]


class Outcome(ExerciseRecord):
    exercise_id: UUID
    status: ExecutionStatus
    active_ms: Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]


class Correction(Model):
    revision: Annotated[int, Field(strict=True, ge=0)]
    exercises: list[Outcome] = Field(min_length=1, max_length=1440)


class ManualSession(Correction):
    version_id: UUID
    mission_id: UUID


class Change(Model):
    id: int
    recorded_at: str
    before: Session | None
    after: Session


class HistorySession(Model):
    session: Session
    manual: bool
    changes: list[Change] = Field(default_factory=list)


class Move(Model):
    mission: DailyMission | None = None
    source: CalendarDate
    destination: CalendarDate
    recorded_at: str


class Reschedule(Model):
    version_id: UUID
    destination: CalendarDate
    adjusted_minutes: Minutes | None = None
    confirmed_resources: set[UUID] = Field(default_factory=set)


class CalendarDay(Model):
    day: CalendarDate
    state: Activity
    mission: DailyMission | None = None
    version_id: UUID | None = None
    sessions: list[HistorySession] = Field(default_factory=list)
    moves: list[Move] = Field(default_factory=list)
    bonus_only: bool = False
    can_reschedule: bool = False
    can_record: bool = False
    budget_minutes: int = 0
    credited_minutes: int = 0
    active_ms: int = 0


class PeriodStats(Model):
    scheduled: int
    completed: int
    partial: int
    missed: int
    active_ms: int
    completion_percentage: float | None


class CalendarPeriod(Model):
    days: list[CalendarDay]
    stats: PeriodStats
