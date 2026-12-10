from datetime import date
from random import choice
from typing import Annotated
from uuid import UUID, uuid4

import sqlalchemy as sa
from pydantic import Field

from backend.database.connection import write_transaction
from backend.modules.calendar.service import TrainingCalendar
from backend.modules.library.models import Resource
from backend.modules.planner.models import (
    CalendarDate,
    DailyMission,
    Minutes,
    Model,
    Revision,
    ScheduledExercise,
    Template,
)
from backend.modules.planner.rules import InvalidPlan, PlannerConflict
from backend.modules.session.models import Session
from backend.modules.session.service import TrainingSessions


class BonusOptions(Model):
    day: CalendarDate
    available: bool
    default_minutes: Minutes


class GenerateBonus(Model):
    minutes: Minutes


class TemplateSelection(Model):
    id: UUID
    revision: Revision


class StartBonus(GenerateBonus):
    id: UUID
    day: CalendarDate
    templates: Annotated[list[TemplateSelection], Field(min_length=1, max_length=1440)]


class BonusPreview(StartBonus):
    exercises: list[ScheduledExercise]


class BonusMissions:
    def __init__(self, sessions: TrainingSessions) -> None:
        self.sessions = sessions
        self.planner = sessions.planner
        self.calendar = TrainingCalendar(sessions)

    def options(self, connection: sa.Connection, today: date) -> BonusOptions:
        configuration = self.planner.profiles.read(connection)
        if configuration is None:
            raise PlannerConflict("Set up your training schedule first.")
        table = self.planner.calendar.missions
        mission = connection.scalar(sa.select(table.c.mission_id).where(table.c.day == today))
        available = self.sessions._active(connection) is None and (
            mission is None
            or any(
                item.session.kind == "regular"
                and item.session.mission_id == mission
                and item.session.status == "completed"
                for item in self.calendar._history(connection, today, today).get(today, [])
            )
        )
        return BonusOptions(
            day=today,
            available=available,
            default_minutes=configuration.schedule.session_minutes,
        )

    def _allowed(self, connection: sa.Connection, today: date, minutes: int) -> None:
        options = self.options(connection, today)
        if not options.available:
            raise PlannerConflict(
                "Finish your current session and today’s scheduled mission first."
            )
        if minutes > options.default_minutes:
            raise InvalidPlan("Choose a duration within your standard daily training budget.")

    def _templates(
        self, connection: sa.Connection, minutes: int
    ) -> tuple[dict[UUID, Template], dict[UUID, Resource]]:
        templates = [
            item
            for item in self.planner.store.template_rows(connection)
            if not item.archived and item.minutes <= minutes
        ]
        resources = self.planner.library.read_many(
            connection, {item.resource_id for item in templates if item.resource_id is not None}
        )
        templates_by_id = {
            item.id: item
            for item in templates
            if item.resource_id is None
            or (
                (resource := resources.get(item.resource_id)) is not None
                and not resource.archived
                and resource.effective_availability == "available"
                and (
                    resource.access_model not in {"paid", "partial"}
                    or resource.access_status in {"has_access", "owned"}
                )
            )
        }
        return templates_by_id, resources

    @staticmethod
    def _exercise(template: Template) -> ScheduledExercise:
        return ScheduledExercise(
            **template.model_dump(exclude={"id", "revision", "built_in", "archived"}),
            id=uuid4(),
            template_id=template.id,
        )

    def generate(self, data: GenerateBonus) -> BonusPreview:
        today = self.sessions.today()
        with self.sessions.engine.connect() as connection:
            self._allowed(connection, today, data.minutes)
            templates, _ = self._templates(connection, data.minutes)
            if not templates:
                raise InvalidPlan(
                    "No available exercise templates fit this duration. "
                    "Choose more time or add an accessible template in Training."
                )
            last_used: dict[UUID, date] = {}
            for day, entries in self.calendar._history(connection, date.min, today).items():
                for entry in entries:
                    for exercise in entry.session.exercises:
                        template_id = exercise.definition.template_id
                        if template_id in templates and exercise.status == "completed":
                            last_used[template_id] = max(day, last_used.get(template_id, date.min))
            remaining = data.minutes
            selected = []
            while eligible := [item for item in templates.values() if item.minutes <= remaining]:
                oldest = min(last_used.get(item.id, date.min) for item in eligible)
                template = choice(
                    [item for item in eligible if last_used.get(item.id, date.min) == oldest]
                )
                selected.append(template)
                del templates[template.id]
                remaining -= template.minutes
            return BonusPreview(
                id=uuid4(),
                day=today,
                minutes=data.minutes,
                templates=[
                    TemplateSelection(id=item.id, revision=item.revision) for item in selected
                ],
                exercises=[self._exercise(item) for item in selected],
            )

    def start(self, data: StartBonus) -> Session:
        table = self.sessions.sessions
        with write_transaction(self.sessions.engine) as connection:
            connection.execute(table.update().where(sa.false()).values(revision=1))
            previous = (
                connection.execute(
                    table.select().where(
                        table.c.day == data.day,
                        table.c.mission_id == data.id,
                        table.c.kind == "bonus",
                    )
                )
                .mappings()
                .one_or_none()
            )
            if previous is not None:
                if previous.kind != "bonus":
                    raise PlannerConflict("Generate a new bonus mission for today.")
                return self.sessions._effective_snapshot(connection, previous)
            if data.day != self.sessions.today():
                raise PlannerConflict("Generate a new bonus mission for today.")
            self._allowed(connection, data.day, data.minutes)
            templates, resources = self._templates(connection, data.minutes)
            selected = []
            for item in data.templates:
                template = templates.pop(item.id, None)
                if template is None or template.revision != item.revision:
                    raise PlannerConflict(
                        "Exercise templates or access changed. Generate a new mission."
                    )
                selected.append(self._exercise(template))
            if sum(item.minutes for item in selected) > data.minutes:
                raise InvalidPlan("The selected exercises exceed the bonus mission budget.")
            mission = DailyMission(id=data.id, day=data.day, exercises=selected)
            return self.sessions.start_mission(connection, None, mission, data.minutes, resources)
