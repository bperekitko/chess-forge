from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import sqlalchemy as sa

from backend.modules.calendar.models import (
    Activity,
    CalendarDay,
    Change,
    Correction,
    HistorySession,
    ManualSession,
    Move,
    Outcome,
    PeriodStats,
    Reschedule,
)
from backend.modules.planner.models import DailyMission, PlanEdit, ScheduledExercise, WeeklyPlan
from backend.modules.planner.rules import InvalidPlan, PlannerConflict, missions
from backend.modules.session.models import Execution, Session
from backend.modules.session.service import TrainingSessions


@dataclass(frozen=True)
class DailyActivity:
    calendar: CalendarDay
    scheduled_id: UUID | None
    scheduled_completed: bool
    scheduled_budget: int
    scheduled_credit: int
    finished_count: int
    finished: dict[UUID, Session]


class TrainingCalendar:
    def __init__(self, sessions: TrainingSessions) -> None:
        self.sessions = sessions
        self.planner = sessions.planner
        self.store = self.planner.calendar
        self.engine = sessions.engine

    def _mission(
        self, connection: sa.Connection, version_id: UUID, mission_id: UUID
    ) -> DailyMission:
        tables = self.planner.store
        mission = (
            connection.execute(
                tables.missions.select().where(
                    tables.missions.c.version_id == version_id,
                    tables.missions.c.id == mission_id,
                )
            )
            .mappings()
            .one()
        )
        exercises = connection.execute(
            tables.exercises.select()
            .where(
                tables.exercises.c.version_id == version_id,
                tables.exercises.c.mission_id == mission_id,
            )
            .order_by(tables.exercises.c.position)
        ).mappings()
        return DailyMission(
            id=mission.id,
            day=mission.day,
            objective=mission.objective,
            adjusted_minutes=mission.adjusted_minutes,
            exercises=[
                ScheduledExercise(
                    **exercise.definition,
                    id=exercise.id,
                    resource_id=exercise.resource_id,
                    template_id=exercise.template_id,
                    confirm_access=exercise.confirm_access,
                )
                for exercise in exercises
            ],
        )

    def _history(
        self, connection: sa.Connection, start: date, end: date
    ) -> dict[date, list[HistorySession]]:
        log = self.store.changes
        changes: defaultdict[UUID, list[Change]] = defaultdict(list)
        for row in connection.execute(
            log.select().where(log.c.day.between(start, end)).order_by(log.c.id)
        ).mappings():
            changes[row.session_id or row.manual_id].append(
                Change(
                    id=row.id,
                    recorded_at=row.recorded_at,
                    before=Session.model_validate(row.before) if row.before else None,
                    after=Session.model_validate(row.after),
                )
            )
        history: defaultdict[date, list[HistorySession]] = defaultdict(list)
        sessions = self.sessions.sessions
        for row in connection.execute(
            sessions.select()
            .where(sessions.c.day.between(start, end))
            .order_by(sessions.c.started_at, sessions.c.id)
        ).mappings():
            entries = changes.pop(row.id, [])
            session = entries[-1].after if entries else self.sessions._snapshot(connection, row)
            history[row.day].append(HistorySession(session=session, manual=False, changes=entries))
        for entries in changes.values():
            session = entries[-1].after
            history[session.day].append(
                HistorySession(session=session, manual=True, changes=entries)
            )
        return history

    def period(self, start: date, end: date, *, details: bool = False) -> list[CalendarDay]:
        span = (end - start).days
        if not 0 <= span <= 365:
            raise InvalidPlan("Choose a date range of up to 366 days.")
        with self.engine.connect() as connection:
            return [
                activity.calendar
                for activity in self.days(
                    connection,
                    start,
                    end,
                    self.sessions.today(),
                    details=details,
                    include_missions=details or span < 7,
                )
            ]

    def days(
        self,
        connection: sa.Connection,
        start: date,
        end: date,
        today: date,
        *,
        details: bool = False,
        include_missions: bool = False,
    ) -> Iterator[DailyActivity]:
        span = (end - start).days
        table = self.store.missions
        moves = self.store.moves
        versions = self.planner.store.versions
        plans = self.planner.store.plans
        scheduled = {
            row.day: row
            for row in connection.execute(
                table.select().where(table.c.day.between(start, end))
            ).mappings()
        }
        move_history: defaultdict[date, list[Move]] = defaultdict(list)
        for row in (
            connection.execute(
                moves.select()
                .where(
                    sa.or_(
                        moves.c.source.between(start, end), moves.c.destination.between(start, end)
                    )
                )
                .order_by(moves.c.id)
            ).mappings()
            if details
            else ()
        ):
            move = Move(
                source=row.source,
                destination=row.destination,
                recorded_at=row.recorded_at,
                mission=self._mission(connection, row.version_id, row.mission_id),
            )
            move_history[row.source].append(move)
            move_history[row.destination].append(move)
        active = {
            row.day: row.id
            for row in connection.execute(
                sa.select(self.planner.store.missions.c.day, self.planner.store.missions.c.id)
                .join(versions, versions.c.id == self.planner.store.missions.c.version_id)
                .join(
                    plans,
                    sa.and_(
                        plans.c.id == versions.c.plan_id,
                        plans.c.revision == versions.c.revision,
                    ),
                )
                .where(
                    plans.c.status == "active",
                    self.planner.store.missions.c.day.between(start, end),
                )
            )
        }
        history = self._history(connection, start, end)
        for index in range(span + 1):
            day = start + timedelta(days=index)
            executions = history.get(day, [])
            planned = scheduled.get(day)
            finished = [item.session for item in executions if item.session.status != "in_progress"]
            regular = [session for session in finished if session.kind == "regular"]
            regular_executions = [item for item in executions if item.session.kind == "regular"]
            matching = [
                session
                for session in regular
                if planned is not None and session.mission_id == planned.mission_id
            ]
            credited = (matching or regular)[-1] if regular else None
            bonus_only = (
                planned is None
                and not regular_executions
                and any(
                    session.kind == "bonus" and session.status == "completed"
                    for session in finished
                )
            )
            if credited:
                state: Activity = "completed" if credited.status == "completed" else "partial"
            elif bonus_only:
                state = "completed"
            elif planned is None and not regular_executions:
                state = "rest"
            else:
                state = "missed" if day < today else "planned"
            reference = (
                planned
                if planned is not None
                else (regular_executions[-1].session if regular_executions else None)
            )
            original = (
                self._mission(connection, reference.version_id, reference.mission_id)
                if reference is not None and reference.version_id is not None and include_missions
                else None
            )
            unexecuted = planned is not None and all(
                item.session.mission_id != planned.mission_id for item in executions
            )
            budget = (
                credited.budget_minutes
                if credited
                else (
                    planned.budget_minutes
                    if planned is not None
                    else regular_executions[-1].session.budget_minutes
                    if regular_executions
                    else 0
                )
            )
            calendar = CalendarDay(
                day=day,
                state=state,
                mission=original,
                version_id=reference.version_id if reference is not None else None,
                sessions=executions if details else [],
                moves=move_history[day] if details else [],
                can_reschedule=unexecuted
                and planned is not None
                and planned.mission_id == active.get(day),
                can_record=unexecuted and day < today,
                budget_minutes=budget,
                credited_minutes=min(
                    budget,
                    sum(
                        ex.definition.minutes
                        for ex in credited.exercises
                        if ex.status == "completed"
                    ),
                )
                if credited
                else 0,
                active_ms=sum(item.session.active_ms for item in executions),
                bonus_only=bonus_only,
            )
            yield DailyActivity(
                calendar=calendar,
                scheduled_id=planned.mission_id if planned is not None else None,
                scheduled_completed=bool(matching and matching[-1].status == "completed"),
                scheduled_budget=planned.budget_minutes if planned is not None else 0,
                scheduled_credit=calendar.credited_minutes if matching else 0,
                finished_count=len(finished),
                finished={session.mission_id: session for session in regular},
            )

    @staticmethod
    def stats(days: list[CalendarDay]) -> PeriodStats:
        # Planned obligations are counted in Scheduled, and omitted from completion until due.
        regular = [day for day in days if not day.bonus_only]
        due = [day for day in regular if day.state in ("completed", "partial", "missed")]
        budget = sum(day.budget_minutes for day in due)
        return PeriodStats(
            scheduled=sum(day.state != "rest" for day in regular),
            completed=sum(day.state == "completed" for day in regular),
            partial=sum(day.state == "partial" for day in regular),
            missed=sum(day.state == "missed" for day in regular),
            active_ms=sum(day.active_ms for day in days),
            completion_percentage=100 * sum(day.credited_minutes for day in due) / budget
            if budget
            else None,
        )

    @staticmethod
    def _apply(session: Session, outcomes: list[Outcome]) -> Session:
        updates = {item.exercise_id: item for item in outcomes}
        if len(updates) != len(outcomes) or updates.keys() != {
            exercise.exercise_id for exercise in session.exercises
        }:
            raise InvalidPlan("Provide exactly one outcome for each exercise.")
        exercises = [
            exercise.model_copy(update=updates[exercise.exercise_id].model_dump())
            for exercise in session.exercises
        ]
        credit = sum(
            exercise.definition.minutes for exercise in exercises if exercise.status == "completed"
        )
        return session.model_copy(
            update={
                "exercises": exercises,
                "active_ms": sum(exercise.active_ms for exercise in exercises),
                "status": "completed"
                if all(ex.status == "completed" for ex in exercises)
                else "partial",
                "completion_percentage": min(100, 100 * credit / session.budget_minutes),
            }
        )

    def correct(self, session_id: UUID, data: Correction) -> Change:
        with self.engine.begin() as connection:
            log = self.store.changes
            connection.execute(log.update().where(sa.false()).values(recorded_at=""))
            last = (
                connection.execute(
                    log.select()
                    .where(sa.or_(log.c.session_id == session_id, log.c.manual_id == session_id))
                    .order_by(log.c.id.desc())
                    .limit(1)
                )
                .mappings()
                .first()
            )
            if data.revision != (last.id if last else 0):
                raise PlannerConflict("This session changed. Reload the day before correcting it.")
            if last:
                before = Session.model_validate(last.after)
                manual = last.manual_id is not None
            else:
                table = self.sessions.sessions
                row = (
                    connection.execute(table.select().where(table.c.id == session_id))
                    .mappings()
                    .first()
                )
                if row is None or row.status == "in_progress":
                    raise PlannerConflict("Only finished sessions can be corrected.")
                before = self.sessions._snapshot(connection, row)
                manual = False
            after = self._apply(before, data.exercises)
            return self._append(connection, before, after, manual=manual)

    def _append(
        self, connection: sa.Connection, before: Session | None, after: Session, *, manual: bool
    ) -> Change:
        log = self.store.changes
        timestamp = datetime.now(UTC).isoformat()
        change_id = connection.execute(
            log.insert()
            .values(
                session_id=None if manual else after.id,
                manual_id=after.id if manual else None,
                day=after.day,
                recorded_at=timestamp,
                before=before.model_dump(mode="json", exclude_computed_fields=True)
                if before
                else None,
                after=after.model_dump(mode="json", exclude_computed_fields=True),
            )
            .returning(log.c.id)
        ).scalar_one()
        return Change(id=change_id, recorded_at=timestamp, before=before, after=after)

    def record(self, day: date, data: ManualSession) -> Change:
        with self.engine.begin() as connection:
            log = self.store.changes
            connection.execute(log.update().where(sa.false()).values(recorded_at=""))
            table = self.store.missions
            row = connection.execute(table.select().where(table.c.day == day)).mappings().first()
            if (
                day >= self.sessions.today()
                or row is None
                or row.version_id != data.version_id
                or row.mission_id != data.mission_id
                or data.revision != 0
            ):
                raise PlannerConflict("Choose an unchanged scheduled day in the past.")
            if any(
                item.session.mission_id == row.mission_id
                for item in self._history(connection, day, day).get(day, [])
            ):
                raise PlannerConflict("This mission already has a session.")
            mission = self._mission(connection, row.version_id, row.mission_id)
            resources = self.planner.library.read_many(
                connection,
                {exercise.resource_id for exercise in mission.exercises if exercise.resource_id},
            )
            exercises = [
                Execution(
                    exercise_id=exercise.id,
                    definition=exercise,
                    resource_name=resources[exercise.resource_id].name
                    if exercise.resource_id in resources
                    else None,
                    resource_url=None,
                    resource_reference=None,
                    status="unfinished",
                    planned_minutes=exercise.minutes,
                    duration_revision=0,
                    active_ms=0,
                )
                for exercise in mission.exercises
                if exercise.id is not None
            ]
            raw = Session(
                id=uuid4(),
                version_id=row.version_id,
                mission_id=row.mission_id,
                day=day,
                status="partial",
                revision=1,
                budget_minutes=row.budget_minutes,
                planned_minutes=mission.planned_minutes,
                running=False,
                current_id=None,
                active_ms=0,
                completion_percentage=0,
                exercises=exercises,
            )
            return self._append(connection, None, self._apply(raw, data.exercises), manual=True)

    def reschedule(self, day: date, data: Reschedule) -> None:
        with self.engine.begin() as connection:
            plans = self.planner.store.plans
            connection.execute(plans.update().where(sa.false()).values(revision=1))
            source = self.planner._active_mission(connection, day)
            table = self.store.missions
            scheduled = (
                connection.execute(table.select().where(table.c.day == day)).mappings().first()
            )
            if (
                source is None
                or scheduled is None
                or scheduled.version_id != data.version_id
                or scheduled.mission_id != source[2].id
            ):
                raise PlannerConflict("The scheduled mission has changed. Reload the calendar.")
            _, plan, mission = source
            if data.destination < self.sessions.today() or data.destination == day:
                raise InvalidPlan("Choose a different date from today onward.")
            if any(item.day == data.destination for item in missions(plan)):
                raise InvalidPlan("The destination already has a scheduled mission.")
            phase = next(
                (
                    phase
                    for phase in plan.phases
                    if phase.starts_on <= data.destination <= phase.ends_on
                ),
                None,
            )
            if phase is None:
                raise InvalidPlan("Choose a destination inside a training phase.")
            head = (
                connection.execute(plans.select().where(plans.c.status == "active"))
                .mappings()
                .one()
            )
            for item in plan.phases:
                for week in item.weeks:
                    week.missions = [entry for entry in week.missions if entry.id != mission.id]
                item.weeks = [week for week in item.weeks if week.missions]
            monday = data.destination - timedelta(days=data.destination.weekday())
            target = next((week for week in phase.weeks if week.starts_on == monday), None)
            if target is None:
                target = WeeklyPlan(starts_on=monday)
                phase.weeks.append(target)
                phase.weeks.sort(key=lambda week: week.starts_on)
            mission.day = data.destination
            mission.adjusted_minutes = data.adjusted_minutes
            mission.adjustment_approved_for = data.destination if data.adjusted_minutes else None
            for exercise in mission.exercises:
                exercise.confirm_access = exercise.resource_id in data.confirmed_resources
                exercise.access_confirmed_for = (
                    data.destination if exercise.confirm_access else None
                )
            target.missions.append(mission)
            # Pydantic excludes destination approvals from serialized plan responses.
            edit = PlanEdit(
                revision=head.revision, **plan.model_dump(exclude={"phases"}), phases=plan.phases
            )
            self.planner.save_in_transaction(connection, edit, head.id)
