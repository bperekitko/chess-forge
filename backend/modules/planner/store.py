from collections import defaultdict
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.engine import RowMapping

from backend.modules.planner.models import (
    DailyMission,
    ExerciseDefinition,
    PlanStatus,
    ScheduledExercise,
    Template,
    TrainingPhase,
    TrainingPlan,
    WeeklyPlan,
)


class PlannerStore:
    def __init__(self, engine: sa.Engine) -> None:
        metadata = sa.MetaData()

        @sa.event.listens_for(metadata, "column_reflect")
        def restore_uuid_type(
            _inspector: sa.Inspector, _table: sa.Table, column: dict[str, Any]
        ) -> None:
            column_type = column["type"]
            if isinstance(column_type, sa.CHAR) and column_type.length == 32:
                column["type"] = sa.Uuid()

        def table(name: str) -> sa.Table:
            return sa.Table(name, metadata, autoload_with=engine)

        self.plans = table("training_plan")
        self.versions = table("training_plan_version")
        self.phases = table("training_phase")
        self.weeks = table("weekly_plan")
        self.missions = table("daily_mission")
        self.templates = table("exercise_template")
        self.exercises = table("scheduled_exercise")

    def heads(self, connection: sa.Connection) -> list[RowMapping]:
        return list(
            connection.execute(
                self.plans.select().order_by(self.plans.c.status, self.plans.c.id)
            ).mappings()
        )

    def read(
        self, connection: sa.Connection, plan_id: UUID, revision: int, status: PlanStatus
    ) -> TrainingPlan:
        v = self.versions
        version = (
            connection.execute(v.select().where(v.c.plan_id == plan_id, v.c.revision == revision))
            .mappings()
            .one()
        )
        version_id = version.id

        def rows(table: sa.Table, order: str) -> Iterator[RowMapping]:
            yield from connection.execute(
                table.select().where(table.c.version_id == version_id).order_by(table.c[order])
            ).mappings()

        exercises: defaultdict[UUID, list[ScheduledExercise]] = defaultdict(list)
        for row in rows(self.exercises, "position"):
            exercises[row.mission_id].append(
                ScheduledExercise(
                    **row.definition,
                    id=row.id,
                    resource_id=row.resource_id,
                    template_id=row.template_id,
                    confirm_access=row.confirm_access,
                )
            )
        missions: defaultdict[UUID, list[DailyMission]] = defaultdict(list)
        for row in rows(self.missions, "day"):
            missions[row.week_id].append(
                DailyMission(
                    id=row.id,
                    day=row.day,
                    objective=row.objective,
                    adjusted_minutes=row.adjusted_minutes,
                    exercises=exercises[row.id],
                )
            )
        weeks: defaultdict[UUID, list[WeeklyPlan]] = defaultdict(list)
        for row in rows(self.weeks, "starts_on"):
            weeks[row.phase_id].append(
                WeeklyPlan(
                    id=row.id,
                    starts_on=row.starts_on,
                    missions=missions[row.id],
                )
            )
        return TrainingPlan(
            name=version.name,
            description=version.description,
            rationale=version.rationale,
            objective=version.objective,
            starts_on=version.starts_on,
            ends_on=version.ends_on,
            campaign_id=version.campaign_id,
            status=status,
            phases=[
                TrainingPhase(
                    id=row.id,
                    name=row.name,
                    objective=row.objective,
                    starts_on=row.starts_on,
                    ends_on=row.ends_on,
                    weeks=weeks[row.id],
                )
                for row in rows(self.phases, "position")
            ],
        )

    def append(
        self, connection: sa.Connection, plan_id: UUID, revision: int, plan: TrainingPlan
    ) -> None:
        version_id = uuid4()
        connection.execute(
            self.versions.insert().values(
                id=version_id,
                plan_id=plan_id,
                revision=revision,
                **plan.model_dump(exclude={"phases", "status"}),
            )
        )

        def add(table: sa.Table, identity: UUID | None, **values: object) -> UUID:
            item_id = identity or uuid4()
            connection.execute(table.insert().values(version_id=version_id, id=item_id, **values))
            return item_id

        for phase_position, phase in enumerate(plan.phases):
            phase_id = add(
                self.phases,
                phase.id,
                position=phase_position,
                **phase.model_dump(exclude={"id", "weeks"}),
            )
            for week in phase.weeks:
                week_id = add(self.weeks, week.id, phase_id=phase_id, starts_on=week.starts_on)
                for mission in week.missions:
                    mission_id = add(
                        self.missions,
                        mission.id,
                        week_id=week_id,
                        **mission.model_dump(exclude={"id", "exercises"}),
                    )
                    for position, exercise in enumerate(mission.exercises):
                        connection.execute(
                            self.exercises.insert().values(
                                version_id=version_id,
                                id=exercise.id or uuid4(),
                                mission_id=mission_id,
                                position=position,
                                template_id=exercise.template_id,
                                resource_id=exercise.resource_id,
                                confirm_access=exercise.confirm_access,
                                definition=exercise.model_dump(
                                    exclude={
                                        "id",
                                        "template_id",
                                        "resource_id",
                                        "confirm_access",
                                    }
                                ),
                            )
                        )

    def template_rows(
        self,
        connection: sa.Connection,
        identities: set[UUID] | None = None,
    ) -> list[Template]:
        query = self.templates.select()
        if identities is not None:
            query = query.where(self.templates.c.id.in_(identities))
        return [
            Template(
                **row.definition,
                id=row.id,
                resource_id=row.resource_id,
                revision=row.revision,
                built_in=row.built_in,
                archived=row.archived,
            )
            for row in connection.execute(query).mappings()
        ]

    @staticmethod
    def template_values(data: ExerciseDefinition) -> dict[str, object]:
        return {
            "resource_id": data.resource_id,
            "definition": data.model_dump(exclude={"resource_id", "revision"}),
        }
