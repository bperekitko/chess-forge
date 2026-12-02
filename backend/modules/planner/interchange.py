"""Version 1 file contracts. Domain rules remain in the Training Planner."""

import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BeforeValidator, ConfigDict, Field, ValidationError

from backend.modules.library.models import AccessModel, AccessStatus, Availability, ResourceType
from backend.modules.planner.models import (
    CalendarDate,
    ExerciseDefinition,
    Model,
    Name,
    Notes,
    Revision,
    TrainingPlan,
)
from backend.modules.profile.schema import CampaignConfiguration, TrainingSchedule

MAX_FILE_BYTES = 1024 * 1024
Eligibility = Literal["allowed", "confirmation_required", "blocked"]


def require_version(value: object) -> object:
    if type(value) is not int or value != 1:
        raise ValueError("Unsupported schema version. Use integer version 1.")
    return value


Version = Annotated[Literal[1], BeforeValidator(require_version)]


class ImportedExercise(ExerciseDefinition):
    instructions: Notes
    completion_criteria: Notes
    template_id: UUID | None = None


class ImportedMission(Model):
    day: CalendarDate
    objective: Notes
    exercises: list[ImportedExercise] = Field(min_length=1, max_length=1440)


class ImportedWeek(Model):
    starts_on: CalendarDate
    missions: list[ImportedMission] = Field(max_length=7)


class ImportedPhase(Model):
    name: Name
    objective: Notes
    starts_on: CalendarDate = Field(alias="start_date")
    ends_on: CalendarDate = Field(alias="end_date")
    weeks: list[ImportedWeek]


class ImportedPlan(Model):
    document_type: Literal["chessforge.training_plan"]
    schema_version: Version
    name: Name
    objective: Notes
    rationale: Notes
    campaign_id: UUID | None = None
    starts_on: CalendarDate = Field(alias="start_date")
    ends_on: CalendarDate = Field(alias="end_date")
    phases: list[ImportedPhase] = Field(min_length=1)

    def to_plan(self) -> TrainingPlan:
        return TrainingPlan.model_validate(
            self.model_dump(exclude={"document_type", "schema_version"})
        )


class ExportedProfile(Model):
    rating: int | None


class ExportedSchedule(TrainingSchedule):
    weekly_budget_minutes: int


class ExportedCampaign(CampaignConfiguration):
    id: UUID


class ExportedResource(Model):
    id: UUID
    name: str
    description: str | None
    resource_type: ResourceType
    category: str | None
    competency_labels: list[str]
    recommended_level: str | None
    difficulty: str | None
    url: str | None
    reference: str | None
    access_model: AccessModel | None
    availability: Availability
    access_status: AccessStatus
    eligibility: Eligibility


class ExportedTemplate(ExerciseDefinition):
    id: UUID
    revision: Revision
    eligibility: Eligibility


class PhaseSummary(Model):
    name: str
    objective: str
    start_date: CalendarDate
    end_date: CalendarDate


class PlanSummary(PhaseSummary):
    id: UUID
    revision: Revision
    rationale: str
    campaign_id: UUID | None
    phases: list[PhaseSummary]


class TrainingContext(Model):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    document_type: Literal["chessforge.training_context"] = "chessforge.training_context"
    schema_version: Version = 1
    exported_at: datetime
    profile: ExportedProfile
    schedule: ExportedSchedule
    campaign: ExportedCampaign | None
    resources: list[ExportedResource]
    exercise_templates: list[ExportedTemplate]
    active_plan: PlanSummary | None


class Issue(Model):
    path: str
    message: str


class InvalidDocument(Exception):
    def __init__(self, issues: list[Issue]) -> None:
        super().__init__("The training plan file is invalid.")
        self.issues = issues


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> object:
    raise ValueError(f"{value} is not a JSON value.")


def parse_plan(raw: bytes) -> TrainingPlan:
    try:
        # A second encoding pass rejects lone surrogate escape sequences before persistence.
        parsed = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant
        )
        json.dumps(parsed, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return ImportedPlan.model_validate(parsed).to_plan()
    except ValidationError as error:
        raise InvalidDocument(
            [
                Issue(
                    path="/"
                    + "/".join(
                        str(part).replace("~", "~0").replace("/", "~1") for part in item["loc"]
                    ),
                    message=item["msg"],
                )
                for item in error.errors()[:100]
            ]
        ) from None
    except (ValueError, RecursionError) as error:
        message = (
            str(error)
            if not isinstance(error, (UnicodeError, RecursionError))
            else ("Use UTF-8 JSON with valid Unicode and reasonable nesting.")
        )
        raise InvalidDocument([Issue(path="/", message=message)]) from None


def file_schemas() -> dict[str, dict[str, Any]]:
    dialect = {"$schema": "https://json-schema.org/draft/2020-12/schema"}
    return {
        "training-context-v1.schema.json": dialect
        | TrainingContext.model_json_schema(mode="serialization"),
        "training-plan-v1.schema.json": dialect | ImportedPlan.model_json_schema(),
    }
