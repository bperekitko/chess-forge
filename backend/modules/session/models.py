from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from backend.modules.planner.models import (
    CalendarDate,
    GuidedScenario,
    Minutes,
    Model,
    Notes,
    Revision,
    ScheduledExercise,
)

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


GuidedStep = Literal["prepare", "practice", "reflect"]
FINAL_GUIDED_STEP: GuidedStep = "reflect"
StepNote = Annotated[str, Field(strict=True, max_length=4000)]


class GuidedProgress(Model):
    model_config = ConfigDict(str_strip_whitespace=False)

    scenario: GuidedScenario
    version: Literal[1] = 1
    revision: Revision = 1
    step: GuidedStep = "prepare"
    notes: dict[GuidedStep, StepNote] = Field(default_factory=dict, max_length=3)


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
