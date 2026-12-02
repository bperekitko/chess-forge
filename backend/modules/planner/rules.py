from collections.abc import Iterator, Mapping
from datetime import date
from uuid import UUID

from backend.modules.library.models import Resource
from backend.modules.planner.models import (
    DailyMission,
    PlannerWarning,
    ScheduledExercise,
    TrainingPlan,
)
from backend.modules.profile.schema import WEEKDAYS, TrainingSchedule


class InvalidPlan(Exception):
    def __init__(self, message: str, path: str = "") -> None:
        super().__init__(message)
        self.path = path


class PlannerConflict(Exception):
    pass


class PlannerNotFound(Exception):
    pass


def base_minutes(schedule: TrainingSchedule, day: date) -> int:
    return schedule.session_minutes if WEEKDAYS[day.weekday()] in schedule.days else 0


def budget_issue(schedule: TrainingSchedule, mission: DailyMission) -> str | None:
    if mission.adjusted_minutes is None and not base_minutes(schedule, mission.day):
        return "This is a rest day. Enter an explicit budget adjustment to schedule a mission."
    budget = mission.adjusted_minutes or base_minutes(schedule, mission.day)
    if mission.planned_minutes > budget:
        return f"Planned duration is {mission.planned_minutes} minutes. The day allows {budget}."
    return None


def resource_issue(resource: Resource, exercise: ScheduledExercise) -> str | None:
    if resource.archived or resource.effective_availability == "unavailable":
        return f"{resource.name} is archived or unavailable."
    if resource.effective_availability == "unknown" and not exercise.confirm_access:
        return f"Confirm access to {resource.name} before using it."
    return None


def mission_locations(plan: TrainingPlan) -> Iterator[tuple[str, DailyMission]]:
    for p, phase in enumerate(plan.phases):
        for w, week in enumerate(phase.weeks):
            for m, mission in enumerate(week.missions):
                yield f"/phases/{p}/weeks/{w}/missions/{m}", mission


def missions(plan: TrainingPlan) -> list[DailyMission]:
    return [mission for phase in plan.phases for week in phase.weeks for mission in week.missions]


def warnings(
    plan: TrainingPlan, schedule: TrainingSchedule, resources: Mapping[UUID, Resource]
) -> list[PlannerWarning]:
    result = []
    for mission in missions(plan):
        if issue := budget_issue(schedule, mission):
            result.append(PlannerWarning(day=mission.day, message=issue))
        for exercise in mission.exercises:
            if exercise.resource_id and (
                issue := resource_issue(resources[exercise.resource_id], exercise)
            ):
                result.append(PlannerWarning(day=mission.day, message=issue))
    return result


def validate_structure(plan: TrainingPlan) -> None:
    if plan.starts_on > plan.ends_on:
        raise InvalidPlan("The plan end date must be on or after its start date.", "/end_date")
    seen_ids: set[UUID] = set()
    seen_days: set[date] = set()

    def unique_id(identity: UUID | None) -> None:
        if identity is not None:
            if identity in seen_ids:
                raise InvalidPlan("A plan item may appear only once.")
            seen_ids.add(identity)

    previous_end = None
    for phase_index, phase in enumerate(plan.phases):
        phase_path = f"/phases/{phase_index}"
        unique_id(phase.id)
        if not plan.starts_on <= phase.starts_on <= phase.ends_on <= plan.ends_on:
            raise InvalidPlan("Each phase must be inside the plan date range.", phase_path)
        if previous_end is not None and phase.starts_on <= previous_end:
            raise InvalidPlan("Phases must be chronological and may not overlap.", phase_path)
        previous_end = phase.ends_on
        previous_week = None
        for week_index, week in enumerate(phase.weeks):
            week_path = f"{phase_path}/weeks/{week_index}"
            unique_id(week.id)
            monday = week.starts_on
            if monday.weekday() or monday > phase.ends_on or (phase.starts_on - monday).days > 6:
                raise InvalidPlan(
                    "A week must start on a Monday and intersect its phase.", week_path
                )
            if previous_week is not None and monday <= previous_week:
                raise InvalidPlan(
                    "Weeks within a phase must be unique and chronological.", week_path
                )
            previous_week = monday
            for mission_index, mission in enumerate(week.missions):
                mission_path = f"{week_path}/missions/{mission_index}"
                unique_id(mission.id)
                if (
                    not phase.starts_on <= mission.day <= phase.ends_on
                    or not 0 <= (mission.day - monday).days <= 6
                ):
                    raise InvalidPlan(
                        "Each mission date must be within its phase and week.", mission_path
                    )
                if mission.day in seen_days:
                    raise InvalidPlan("A plan may contain only one mission per date.", mission_path)
                if not mission.exercises:
                    raise InvalidPlan(
                        "Each scheduled mission requires at least one exercise.", mission_path
                    )
                seen_days.add(mission.day)
                for exercise in mission.exercises:
                    unique_id(exercise.id)
