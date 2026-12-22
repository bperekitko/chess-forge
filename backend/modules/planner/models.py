from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from backend.modules.library.models import Label
from backend.modules.profile.schema import CampaignConfiguration, TrainingSchedule

CalendarDate = Annotated[date, BeforeValidator(CampaignConfiguration.require_calendar_date)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Notes = Annotated[str, StringConstraints(max_length=4000)]
Minutes = Annotated[int, Field(strict=True, ge=1, le=1440)]
Revision = Annotated[int, Field(strict=True, ge=1)]
PlanStatus = Literal["inactive", "active", "archived"]
ExerciseType = Literal["time", "quantity", "mastery", "study", "analysis", "review", "assessment"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ExerciseContent(Model):
    name: Name
    exercise_type: ExerciseType
    minutes: Minutes
    category: Label | None = None
    competency_labels: list[Label] = Field(default_factory=list, max_length=20)
    difficulty: Label | None = None
    tool: Label | None = None
    resource_id: UUID | None = None
    instructions: Notes = ""
    completion_criteria: Notes = ""
    result_metrics: Notes = ""
    repetition_rules: Notes = ""


GuidedScenario = Literal["guided_practice"]


class ExerciseDefinition(ExerciseContent):
    guided_scenario: GuidedScenario | None = None


class Template(ExerciseDefinition):
    id: UUID
    revision: Revision
    built_in: bool
    archived: bool


class TemplateEdit(ExerciseDefinition):
    revision: Revision


class ScheduledExercise(ExerciseDefinition):
    id: UUID | None = None
    template_id: UUID | None = None
    confirm_access: bool = False
    access_confirmed_for: CalendarDate | None = Field(default=None, exclude=True)


class DailyMission(Model):
    id: UUID | None = None
    day: CalendarDate
    objective: Notes = ""
    adjusted_minutes: Minutes | None = None
    adjustment_approved_for: CalendarDate | None = Field(default=None, exclude=True)
    exercises: list[ScheduledExercise] = Field(default_factory=list, max_length=1440)

    @property
    def planned_minutes(self) -> int:
        return sum(exercise.minutes for exercise in self.exercises)


class WeeklyPlan(Model):
    id: UUID | None = None
    starts_on: CalendarDate
    missions: list[DailyMission] = Field(default_factory=list, max_length=7)


class TrainingPhase(Model):
    id: UUID | None = None
    name: Name
    objective: Notes = ""
    starts_on: CalendarDate
    ends_on: CalendarDate
    weeks: list[WeeklyPlan] = Field(default_factory=list)


class TrainingPlan(Model):
    name: Name
    description: Notes = ""
    rationale: Notes = ""
    objective: Notes = ""
    starts_on: CalendarDate
    ends_on: CalendarDate
    campaign_id: UUID | None = None
    status: PlanStatus = "inactive"
    phases: list[TrainingPhase] = Field(default_factory=list)


class PlanEdit(TrainingPlan):
    revision: Revision


class PlannerWarning(Model):
    day: CalendarDate
    message: str


class SavedPlan(PlanEdit):
    id: UUID
    campaign_goal: str | None
    warnings: list[PlannerWarning]


class PlannerContext(Model):
    schedule: TrainingSchedule
    campaign_id: UUID | None
    campaign_goal: str | None


class TodayMission(Model):
    day: CalendarDate
    state: Literal["mission", "rest", "training_day"]
    mission: DailyMission | None = None
    resources: dict[UUID, str] = Field(default_factory=dict)
    warnings: list[PlannerWarning] = Field(default_factory=list)
