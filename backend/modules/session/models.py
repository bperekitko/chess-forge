from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, computed_field

from backend.modules.planner.models import (
    CalendarDate,
    Minutes,
    Model,
    Notes,
    Revision,
    ScheduledExercise,
)
from backend.modules.session.guided import GuidedProgress, GuidedStep

SessionKind = Literal["regular", "bonus"]
SessionStatus = Literal["in_progress", "completed", "partial"]
ExecutionStatus = Literal["unfinished", "completed", "skipped"]
Difficulty = Annotated[int, Field(strict=True, ge=1, le=5)]


class StartSession(Model):
    day: CalendarDate
    mission_id: UUID


class ExerciseRecord(Model):
    result: Notes = ""
    notes: Notes = ""
    difficulty: Difficulty | None = None


class ExecutionRecord(ExerciseRecord):
    guided_progress: GuidedProgress | None = None


class SessionCommand(Model):
    revision: Revision


class TimerCommand(SessionCommand):
    action: Literal["pause", "resume"]


class ExerciseCommand(SessionCommand):
    action: Literal["save", "complete", "skip", "finish"]
    exercise_id: UUID
    record: ExerciseRecord | None = None


class AdjustExercise(SessionCommand):
    action: Literal["duration"]
    exercise_id: UUID
    minutes: Minutes


class MoveExercise(SessionCommand):
    action: Literal["move"]
    exercise_id: UUID
    direction: Literal["up", "down"]


Command = Annotated[
    TimerCommand | ExerciseCommand | AdjustExercise | MoveExercise,
    Field(discriminator="action"),
]


class Execution(ExecutionRecord):
    exercise_id: UUID
    definition: ScheduledExercise
    resource_name: str | None
    resource_url: str | None
    resource_reference: str | None
    status: ExecutionStatus
    planned_minutes: Minutes
    duration_revision: int
    active_ms: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def guided_steps(self) -> tuple[GuidedStep, ...]:
        return self.guided_progress.steps if self.guided_progress else ()


class Session(Model):
    id: UUID
    version_id: UUID | None
    mission_id: UUID
    kind: SessionKind = "regular"
    day: CalendarDate
    status: SessionStatus
    revision: Revision
    budget_minutes: int
    planned_minutes: int
    running: bool
    current_id: UUID | None
    active_ms: int
    completion_percentage: float
    exercises: list[Execution]
    corrected: bool = False
