from datetime import date
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert

from backend.modules.library.catalogue import CATALOGUE
from backend.modules.library.models import Resource
from backend.modules.library.store import ResourceStore
from backend.modules.planner.calendar_store import CalendarSchedule
from backend.modules.planner.models import (
    DailyMission,
    ExerciseDefinition,
    PlanEdit,
    PlannerContext,
    SavedPlan,
    Template,
    TemplateEdit,
    TodayMission,
    TrainingPlan,
)
from backend.modules.planner.rules import (
    InvalidPlan,
    PlannerConflict,
    PlannerNotFound,
    base_minutes,
    budget_issue,
    mission_locations,
    missions,
    resource_issue,
    validate_structure,
    warnings,
)
from backend.modules.planner.store import PlannerStore
from backend.modules.profile.store import ProfileStore


class TrainingPlanner:
    def __init__(self, engine: sa.Engine, profiles: ProfileStore, library: ResourceStore) -> None:
        self.engine = engine
        self.store = PlannerStore(engine)
        self.calendar = CalendarSchedule(engine, self.store.plans.metadata)
        self.calendar_today = date.today
        self.profiles = profiles
        self.library = library

    def seed(self) -> None:
        free_resources = {item.name: item.id for item in CATALOGUE if item.access_model == "free"}
        catalogue = (
            (
                "a4713d26-e485-4b6a-9b76-856e6ec747ca",
                "Tactical warm-up",
                "Tactics",
                "Lichess Puzzles",
                "Solve tactical puzzles. Check the opponent's best reply.",
            ),
            (
                "a8c3572c-810b-4ddc-b9e2-12144c7540f7",
                "Endgame practice",
                "Endgames",
                "Lichess Practice",
                "Choose an endgame and explain the winning or drawing method.",
            ),
        )
        with self.engine.begin() as connection:
            for identity, name, category, resource, instructions in catalogue:
                data = ExerciseDefinition(
                    name=name,
                    category=category,
                    exercise_type="time",
                    minutes=10,
                    resource_id=free_resources[resource],
                    instructions=instructions,
                )
                connection.execute(
                    insert(self.store.templates)
                    .values(
                        id=UUID(identity),
                        revision=1,
                        built_in=True,
                        archived=False,
                        **self.store.template_values(data),
                    )
                    .on_conflict_do_nothing(index_elements=["id"])
                )

    def _context(self, connection: sa.Connection) -> PlannerContext:
        config = self.profiles.read(connection)
        if config is None:
            raise PlannerConflict("Complete setup before using the Training Planner.")
        campaigns = self.profiles.campaigns
        campaign_id = connection.execute(
            sa.select(campaigns.c.id).where(campaigns.c.active.is_(True))
        ).scalar_one_or_none()
        return PlannerContext(
            schedule=config.schedule,
            campaign_id=campaign_id,
            campaign_goal=config.campaign.goal if config.campaign else None,
        )

    def context(self) -> PlannerContext:
        with self.engine.connect() as connection:
            return self._context(connection)

    def _campaign_goal(self, connection: sa.Connection, campaign_id: UUID | None) -> str | None:
        if campaign_id is None:
            return None
        campaigns = self.profiles.campaigns
        result: str | None = connection.execute(
            sa.select(campaigns.c.goal).where(campaigns.c.id == campaign_id)
        ).scalar_one_or_none()
        return result

    def _resources(self, connection: sa.Connection, plan: TrainingPlan) -> dict[UUID, Resource]:
        return self.library.read_many(
            connection,
            {
                exercise.resource_id
                for mission in missions(plan)
                for exercise in mission.exercises
                if exercise.resource_id is not None
            },
        )

    def list_plans(self) -> list[SavedPlan]:
        with self.engine.connect() as connection:
            heads = self.store.heads(connection)
            if not heads:
                return []
            schedule = self._context(connection).schedule
            result = []
            for head in heads:
                plan = self.store.read(connection, head.id, head.revision, head.status)
                result.append(
                    SavedPlan(
                        **plan.model_dump(),
                        id=head.id,
                        revision=head.revision,
                        campaign_goal=self._campaign_goal(connection, plan.campaign_id),
                        warnings=warnings(plan, schedule, self._resources(connection, plan)),
                    )
                )
            return result

    def save(self, data: TrainingPlan, plan_id: UUID | None = None) -> SavedPlan:
        with self.engine.begin() as connection:
            return self.save_in_transaction(connection, data, plan_id)

    def save_in_transaction(
        self,
        connection: sa.Connection,
        data: TrainingPlan,
        plan_id: UUID | None = None,
        *,
        new_plan_id: UUID | None = None,
    ) -> SavedPlan:
        # Claim the write lock before reading current settings and references.
        validate_structure(data)
        plans = self.store.plans
        previous = None
        if plan_id is None:
            plan_id = new_plan_id or uuid4()
            revision = 1
            connection.execute(
                plans.insert().values(
                    id=plan_id,
                    revision=revision,
                    status="inactive",
                )
            )
            if data.status == "archived":
                raise InvalidPlan("Create an inactive or active plan first.")
        else:
            if not isinstance(data, PlanEdit):
                raise InvalidPlan("A plan update requires its revision.")
            revision = data.revision + 1
            actual_status = connection.execute(
                plans.update()
                .where(
                    plans.c.id == plan_id,
                    plans.c.revision == data.revision,
                    plans.c.status != "archived",
                )
                .values(revision=revision)
                .returning(plans.c.status)
            ).scalar_one_or_none()
            if actual_status is None:
                raise PlannerConflict("This plan has changed or is archived. Reload your plans.")
            previous = self.store.read(connection, plan_id, data.revision, actual_status)
            if data.status == "archived" and data.model_dump(
                exclude={"status", "revision"}
            ) != previous.model_dump(exclude={"status"}):
                raise InvalidPlan("Save edits before archiving the plan.")
        context = self._context(connection)
        self.validate_campaign(data, previous, context)
        if (
            data.status == "active"
            and connection.execute(
                sa.select(plans.c.id).where(
                    plans.c.status == "active",
                    plans.c.id != plan_id,
                )
            ).first()
        ):
            raise PlannerConflict("Deactivate the current active plan first.")
        resources = self._resources(connection, data)
        self.validate_assignments(connection, data, previous, context, resources)
        connection.execute(plans.update().where(plans.c.id == plan_id).values(status=data.status))
        plan = TrainingPlan.model_validate(data.model_dump(exclude={"revision"}))
        self.store.append(connection, plan_id, revision, plan)
        saved = self.store.read(connection, plan_id, revision, plan.status)
        versions = self.store.versions
        version = (
            connection.execute(
                versions.select().where(
                    versions.c.plan_id == plan_id, versions.c.revision == revision
                )
            )
            .mappings()
            .one()
        )
        previous_version = (
            connection.scalar(
                sa.select(versions.c.id).where(
                    versions.c.plan_id == plan_id, versions.c.revision == revision - 1
                )
            )
            if previous
            else None
        )
        self.calendar.publish(
            connection,
            previous,
            saved,
            version,
            previous_version,
            context.schedule,
            self.calendar_today(),
        )
        return SavedPlan(
            **saved.model_dump(),
            id=plan_id,
            revision=revision,
            campaign_goal=self._campaign_goal(connection, saved.campaign_id),
            warnings=warnings(saved, context.schedule, resources),
        )

    @staticmethod
    def validate_campaign(
        data: TrainingPlan,
        previous: TrainingPlan | None,
        context: PlannerContext,
    ) -> None:
        if (
            data.campaign_id is not None
            and data.campaign_id != context.campaign_id
            and (previous is None or data.campaign_id != previous.campaign_id)
        ):
            raise InvalidPlan(
                "Only the current campaign can be attached to a plan.", "/campaign_id"
            )

    def validate_assignments(
        self,
        connection: sa.Connection,
        plan: TrainingPlan,
        previous: TrainingPlan | None,
        context: PlannerContext,
        resources: dict[UUID, Resource],
    ) -> None:
        old_phases = previous.phases if previous else []
        phase_ids = {phase.id for phase in old_phases}
        week_ids = {week.id for phase in old_phases for week in phase.weeks}
        old_missions = {mission.id: mission for mission in missions(previous)} if previous else {}
        old_exercises = {
            exercise.id: (mission, exercise)
            for mission in old_missions.values()
            for exercise in mission.exercises
        }
        active_templates = {
            template.id
            for template in self.store.template_rows(
                connection,
                {
                    exercise.template_id
                    for mission in missions(plan)
                    for exercise in mission.exercises
                    if exercise.template_id is not None
                },
            )
            if not template.archived
        }

        def retained(identity: UUID | None, known: bool) -> None:
            if identity is not None and not known:
                raise InvalidPlan("A plan item ID does not belong to the current revision.")

        for phase in plan.phases:
            retained(phase.id, phase.id in phase_ids)
            for week in phase.weeks:
                retained(week.id, week.id in week_ids)

        activating = plan.status == "active" and (previous is None or previous.status != "active")
        for path, mission in mission_locations(plan):
            original = old_missions.get(mission.id)
            retained(mission.id, original is not None)
            moved = original is not None and original.day != mission.day
            if original is not None and moved:
                executions = self.calendar.sessions
                history = self.calendar.changes
                recorded = connection.execute(
                    sa.select(executions.c.id)
                    .where(executions.c.mission_id == mission.id, executions.c.day == original.day)
                    .limit(1)
                ).first()
                manual = connection.execute(
                    sa.select(history.c.id)
                    .where(
                        history.c.manual_id.is_not(None),
                        history.c.day == original.day,
                        history.c.after["mission_id"].as_string() == str(mission.id),
                    )
                    .limit(1)
                ).first()
                if recorded or manual:
                    raise InvalidPlan("A mission with a recorded execution cannot be moved.", path)
            if (
                moved
                and mission.adjusted_minutes is not None
                and (mission.adjustment_approved_for != mission.day)
            ):
                raise InvalidPlan(
                    "Approve a fresh budget adjustment for the destination date.", path
                )
            changed_workload = (
                original is None
                or original.day != mission.day
                or original.adjusted_minutes != mission.adjusted_minutes
                or original.planned_minutes < mission.planned_minutes
            )
            if plan.status != "archived" and (activating or changed_workload):
                if issue := budget_issue(context.schedule, mission):
                    raise InvalidPlan(f"{mission.day}: {issue}", path)
            for index, exercise in enumerate(mission.exercises):
                exercise_path = f"{path}/exercises/{index}"
                prior_mission, prior_exercise = old_exercises.get(exercise.id, (None, None))
                retained(exercise.id, prior_mission is not None)
                changed_date = moved or (
                    prior_mission is not None and prior_mission.day != mission.day
                )
                previous_exercise = (
                    prior_exercise
                    if prior_mission is not None
                    and prior_mission.id == mission.id
                    and not changed_date
                    else None
                )
                if (
                    exercise.template_id is not None
                    and exercise.template_id not in active_templates
                    and (
                        previous_exercise is None
                        or previous_exercise.template_id != exercise.template_id
                    )
                ):
                    raise InvalidPlan(
                        f"{mission.day} · {exercise.name}: "
                        "An archived or unknown template cannot be assigned.",
                        f"{exercise_path}/template_id",
                    )
                if exercise.resource_id is None:
                    continue
                resource = resources.get(exercise.resource_id)
                if resource is None:
                    raise InvalidPlan(
                        f"{mission.day} · {exercise.name}: A referenced resource does not exist.",
                        f"{exercise_path}/resource_id",
                    )
                if (
                    changed_date
                    and resource.effective_availability == "unknown"
                    and not resource.archived
                    and (
                        not exercise.confirm_access or exercise.access_confirmed_for != mission.day
                    )
                ):
                    raise InvalidPlan(
                        f"{mission.day} · {exercise.name}: "
                        f"Confirm access to {resource.name} for the destination date.",
                        f"{exercise_path}/resource_id",
                    )
                if (
                    previous_exercise is None
                    or previous_exercise.resource_id != exercise.resource_id
                    or previous_exercise.confirm_access != exercise.confirm_access
                ):
                    if issue := resource_issue(resource, exercise):
                        raise InvalidPlan(
                            f"{mission.day} · {exercise.name}: {issue}",
                            f"{exercise_path}/resource_id",
                        )

    def _active_mission(
        self, connection: sa.Connection, day: date
    ) -> tuple[UUID, TrainingPlan, DailyMission] | None:
        plans = self.store.plans
        head = connection.execute(plans.select().where(plans.c.status == "active")).first()
        if head is None:
            return None
        plan = self.store.read(connection, head.id, head.revision, head.status)
        mission = next((item for item in missions(plan) if item.day == day), None)
        if mission is None:
            return None
        versions = self.store.versions
        version_id = connection.execute(
            sa.select(versions.c.id).where(
                versions.c.plan_id == head.id, versions.c.revision == head.revision
            )
        ).scalar_one()
        return version_id, plan, mission

    def session_mission(
        self, connection: sa.Connection, day: date, mission_id: UUID
    ) -> tuple[UUID, DailyMission, int, dict[UUID, Resource]]:
        source = self._active_mission(connection, day)
        if source is None or source[2].id != mission_id:
            raise PlannerConflict("Today’s mission has changed. Reload today’s training.")
        version_id, plan, mission = source
        schedule = self._context(connection).schedule
        budget = mission.adjusted_minutes or base_minutes(schedule, day) or mission.planned_minutes
        return version_id, mission, budget, self._resources(connection, plan)

    def today(self, day: date) -> TodayMission:
        with self.engine.connect() as connection:
            schedule = self._context(connection).schedule
            source = self._active_mission(connection, day)
            if source:
                _, plan, mission = source
                resources = self._resources(connection, plan)
                return TodayMission(
                    day=day,
                    state="mission",
                    mission=mission,
                    resources={
                        exercise.resource_id: resources[exercise.resource_id].name
                        for exercise in mission.exercises
                        if exercise.resource_id is not None
                    },
                    warnings=[
                        item for item in warnings(plan, schedule, resources) if item.day == day
                    ],
                )
            return TodayMission(
                day=day, state="training_day" if base_minutes(schedule, day) else "rest"
            )

    def templates(self) -> list[Template]:
        with self.engine.connect() as connection:
            return sorted(
                self.store.template_rows(connection), key=lambda item: item.name.casefold()
            )

    def save_template(self, data: ExerciseDefinition, template_id: UUID | None = None) -> Template:
        table = self.store.templates
        values = self.store.template_values(data)
        with self.engine.begin() as connection:
            if template_id is None:
                template_id = uuid4()
                connection.execute(
                    table.insert().values(
                        id=template_id,
                        revision=1,
                        built_in=False,
                        archived=False,
                        **(values | {"resource_id": None}),
                    )
                )
                if data.resource_id is not None:
                    self._validate_template_resource(connection, data.resource_id)
                    connection.execute(
                        table.update()
                        .where(table.c.id == template_id)
                        .values(resource_id=data.resource_id)
                    )
            else:
                if not isinstance(data, TemplateEdit):
                    raise InvalidPlan("A template update requires its revision.")
                row = connection.execute(
                    table.update()
                    .where(
                        table.c.id == template_id,
                        table.c.revision == data.revision,
                        table.c.archived.is_(False),
                    )
                    .values(revision=data.revision + 1)
                    .returning(table.c.resource_id)
                ).one_or_none()
                if row is None:
                    raise PlannerConflict(
                        "This template has changed or is archived. Reload templates."
                    )
                if data.resource_id is not None and data.resource_id != row.resource_id:
                    self._validate_template_resource(connection, data.resource_id)
                connection.execute(table.update().where(table.c.id == template_id).values(**values))
            return self.store.template_rows(connection, {template_id})[0]

    def _validate_template_resource(self, connection: sa.Connection, resource_id: UUID) -> None:
        resource = self.library.read_many(connection, {resource_id}).get(resource_id)
        if (
            resource is None
            or resource.archived
            or resource.effective_availability == "unavailable"
        ):
            raise InvalidPlan("Choose an existing resource that is not archived or unavailable.")

    def archive_template(self, template_id: UUID, revision: int) -> None:
        table = self.store.templates
        with self.engine.begin() as connection:
            changed = connection.execute(
                table.update()
                .where(
                    table.c.id == template_id,
                    table.c.revision == revision,
                    table.c.archived.is_(False),
                )
                .values(archived=True, revision=revision + 1)
                .returning(table.c.id)
            ).first()
            if changed is None:
                if not self.store.template_rows(connection, {template_id}):
                    raise PlannerNotFound("Template not found.")
                raise PlannerConflict("This template has changed or is archived. Reload templates.")
