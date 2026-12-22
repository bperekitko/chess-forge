from collections.abc import Callable
from datetime import UTC, date, datetime
from time import monotonic_ns
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.engine import RowMapping

from backend.database.connection import write_transaction
from backend.modules.library.models import Resource
from backend.modules.planner.models import DailyMission
from backend.modules.planner.rules import InvalidPlan, PlannerConflict
from backend.modules.planner.service import TrainingPlanner
from backend.modules.session.models import (
    FINAL_GUIDED_STEP,
    AdjustExercise,
    Command,
    Execution,
    ExecutionRecord,
    ExerciseCommand,
    GuidedProgress,
    MoveExercise,
    Session,
    StartSession,
)

PRESENCE_GRACE_MS = 6_000


def monotonic_ms() -> int:
    return monotonic_ns() // 1_000_000


class TrainingSessions:
    def __init__(
        self,
        planner: TrainingPlanner,
        clock: Callable[[], int] = monotonic_ms,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.planner = planner
        self.engine = planner.engine
        self.clock = clock
        self.today = today
        metadata = planner.store.plans.metadata
        self.sessions = sa.Table("training_session", metadata, autoload_with=self.engine)
        self.executions = sa.Table("exercise_execution", metadata, autoload_with=self.engine)

    def _active(self, connection: sa.Connection) -> RowMapping | None:
        table = self.sessions
        return (
            connection.execute(table.select().where(table.c.status == "in_progress"))
            .mappings()
            .one_or_none()
        )

    def _exercises(self, connection: sa.Connection, session_id: UUID) -> list[RowMapping]:
        table = self.executions
        return list(
            connection.execute(
                table.select().where(table.c.session_id == session_id).order_by(table.c.position)
            ).mappings()
        )

    @staticmethod
    def _pending(rows: list[RowMapping]) -> list[RowMapping]:
        return [row for row in rows if row.status == "unfinished"]

    def _set_exercise(self, connection: sa.Connection, row: RowMapping, **values: object) -> None:
        table = self.executions
        connection.execute(
            table.update()
            .where(table.c.session_id == row.session_id, table.c.exercise_id == row.exercise_id)
            .values(**values)
        )

    def _set_session(self, connection: sa.Connection, session_id: UUID, **values: object) -> None:
        connection.execute(
            self.sessions.update().where(self.sessions.c.id == session_id).values(**values)
        )

    def _snapshot(self, connection: sa.Connection, row: RowMapping) -> Session:
        rows = self._exercises(connection, row.id)
        pending = self._pending(rows)
        current_id = pending[0].exercise_id if pending and row.status == "in_progress" else None
        exercises = [
            Execution.model_validate(
                {key: item[key] for key in Execution.model_fields if key in item}
            )
            for item in rows
        ]
        now = self.clock()
        running = row.anchor_ms is not None and now < row.presence_until_ms
        for exercise in exercises:
            if exercise.exercise_id == current_id and row.anchor_ms is not None:
                exercise.active_ms += max(0, min(now, row.presence_until_ms) - row.anchor_ms)
        credit = sum(
            exercise.definition.minutes for exercise in exercises if exercise.status == "completed"
        )
        return Session(
            id=row.id,
            version_id=row.version_id,
            kind=row.kind,
            mission_id=row.mission_id,
            day=row.day,
            status=row.status,
            revision=row.revision,
            budget_minutes=row.budget_minutes,
            planned_minutes=row.planned_minutes,
            running=running,
            current_id=current_id,
            active_ms=sum(exercise.active_ms for exercise in exercises),
            completion_percentage=min(100, 100 * credit / row.budget_minutes),
            exercises=exercises,
        )

    def _effective_snapshot(self, connection: sa.Connection, row: RowMapping) -> Session:
        if row.status != "in_progress":
            changes = self.planner.calendar.changes
            after = connection.scalar(
                sa.select(changes.c.after)
                .where(changes.c.session_id == row.id)
                .order_by(changes.c.id.desc())
                .limit(1)
            )
            if after is not None:
                return Session.model_validate(after).model_copy(update={"corrected": True})
        return self._snapshot(connection, row)

    def overview(self, day: date) -> Session | None:
        table = self.sessions
        with self.engine.connect() as connection:
            row = self._active(connection)
            if row is None:
                row = (
                    connection.execute(
                        table.select()
                        .where(table.c.day == day)
                        .order_by(table.c.started_at.desc(), table.c.id.desc())
                        .limit(1)
                    )
                    .mappings()
                    .first()
                )
            return self._effective_snapshot(connection, row) if row is not None else None

    def start(self, data: StartSession) -> Session:
        table = self.sessions
        with write_transaction(self.engine) as connection:
            # SQLite serializes the decision and the writes before we read the active plan.
            connection.execute(table.update().where(sa.false()).values(revision=1))
            previous = (
                connection.execute(
                    table.select().where(
                        table.c.day == data.day,
                        table.c.mission_id == data.mission_id,
                        table.c.kind == "regular",
                    )
                )
                .mappings()
                .one_or_none()
            )
            if previous is not None:
                return self._effective_snapshot(connection, previous)
            if self._active(connection) is not None:
                raise PlannerConflict("Finish the current training session first.")
            if data.day != self.today():
                raise InvalidPlan("Only today’s mission can be started.")
            source = self.planner.session_mission(connection, data.day, data.mission_id)
            version_id, mission, budget, resources = source
            return self.start_mission(connection, version_id, mission, budget, resources)

    def start_mission(
        self,
        connection: sa.Connection,
        version_id: UUID | None,
        mission: DailyMission,
        budget: int,
        resources: dict[UUID, Resource],
    ) -> Session:
        table = self.sessions
        if not mission.exercises:
            raise InvalidPlan("Today’s mission has no exercises.")
        session_id = uuid4()
        now = self.clock()
        connection.execute(
            table.insert().values(
                id=session_id,
                version_id=version_id,
                kind="bonus" if version_id is None else "regular",
                mission_id=mission.id,
                day=mission.day,
                status="in_progress",
                revision=1,
                budget_minutes=budget,
                planned_minutes=mission.planned_minutes,
                started_at=datetime.now(UTC).isoformat(),
                anchor_ms=now,
                presence_until_ms=now + PRESENCE_GRACE_MS,
            )
        )
        executions: list[dict[str, object]] = []
        has_guided = any(exercise.guided_scenario for exercise in mission.exercises)
        for index, exercise in enumerate(mission.exercises):
            resource = resources.get(exercise.resource_id) if exercise.resource_id else None
            execution: dict[str, object] = {
                "session_id": session_id,
                "exercise_id": exercise.id,
                "original_position": index,
                "position": index,
                "definition": exercise.model_dump(mode="json"),
                "resource_name": resource.name if resource else None,
                "resource_url": resource.url if resource else None,
                "resource_reference": resource.reference if resource else None,
                "status": "unfinished",
                "planned_minutes": exercise.minutes,
                "active_ms": 0,
                "result": "",
                "notes": "",
                "difficulty": None,
            }
            if has_guided:
                execution["guided_progress"] = (
                    GuidedProgress(scenario=exercise.guided_scenario).model_dump(mode="json")
                    if exercise.guided_scenario
                    else None
                )
            executions.append(execution)
        connection.execute(self.executions.insert(), executions)
        row = connection.execute(table.select().where(table.c.id == session_id)).mappings().one()
        return self._snapshot(connection, row)

    def _settle(
        self, connection: sa.Connection, session: RowMapping, current: RowMapping, now: int
    ) -> None:
        if session.anchor_ms is not None:
            self._set_exercise(
                connection,
                current,
                active_ms=current.active_ms
                + max(0, min(now, session.presence_until_ms) - session.anchor_ms),
            )

    def apply(self, session_id: UUID, command: Command) -> Session:
        table = self.sessions
        with write_transaction(self.engine) as connection:
            row = (
                connection.execute(
                    table.update()
                    .where(
                        table.c.id == session_id,
                        table.c.status == "in_progress",
                        table.c.revision == command.revision,
                    )
                    .values(revision=command.revision + 1)
                    .returning(*table.c)
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise PlannerConflict("The session has changed. Reload the current session.")
            pending = self._pending(self._exercises(connection, session_id))
            current = pending[0]
            now = self.clock()
            running = row.anchor_ms is not None and now < row.presence_until_ms
            self._settle(connection, row, current, now)
            if isinstance(command, (ExerciseCommand, AdjustExercise, MoveExercise)):
                target = next(
                    (item for item in pending if item.exercise_id == command.exercise_id), None
                )
                if target is None:
                    raise PlannerConflict("Choose an unfinished exercise.")
                if isinstance(command, ExerciseCommand):
                    if command.action != "skip" and target != current:
                        raise PlannerConflict("Choose the current exercise.")
                    values = command.record.model_dump() if command.record is not None else {}
                    progress = target.get("guided_progress")
                    if (
                        command.action == "complete"
                        and progress is not None
                        and GuidedProgress.model_validate(progress).step != FINAL_GUIDED_STEP
                    ):
                        raise InvalidPlan(
                            "Go to the final guided step before completing the exercise."
                        )
                    if command.action in {"complete", "skip"}:
                        values["status"] = (
                            "completed" if command.action == "complete" else "skipped"
                        )
                        pending.remove(target)
                    if values:
                        self._set_exercise(connection, target, **values)
                    if command.action in {"complete", "skip"} and target == current:
                        running = True
                elif isinstance(command, AdjustExercise):
                    if target.planned_minutes != command.minutes:
                        self._set_exercise(
                            connection,
                            target,
                            planned_minutes=command.minutes,
                            duration_revision=target.duration_revision + 1,
                        )
                else:
                    index = pending.index(target)
                    neighbor_index = index + (-1 if command.direction == "up" else 1)
                    if not 0 <= neighbor_index < len(pending):
                        raise InvalidPlan("The exercise is already at the edge of the queue.")
                    neighbor = pending[neighbor_index]
                    self._set_exercise(connection, target, position=neighbor.position)
                    self._set_exercise(connection, neighbor, position=target.position)
            else:
                if running == (command.action == "resume"):
                    raise PlannerConflict("The timer is already in that state.")
                running = command.action == "resume"

            if command.action == "finish" or not pending:
                exercises = self._exercises(connection, session_id)
                complete = all(item.status == "completed" for item in exercises)
                self._set_session(
                    connection,
                    session_id,
                    anchor_ms=None,
                    presence_until_ms=None,
                    status="completed" if complete else "partial",
                    finished_at=datetime.now(UTC).isoformat(),
                )
            else:
                self._set_session(
                    connection,
                    session_id,
                    anchor_ms=now if running else None,
                    presence_until_ms=now + PRESENCE_GRACE_MS if running else None,
                )
            updated = (
                connection.execute(table.select().where(table.c.id == session_id)).mappings().one()
            )
            return self._snapshot(connection, updated)

    def reset(self, session_id: UUID) -> None:
        table = self.sessions
        finished = sa.and_(table.c.id == session_id, table.c.status.in_(("completed", "partial")))
        with write_transaction(self.engine) as connection:
            changes = self.planner.calendar.changes
            connection.execute(
                changes.delete().where(
                    changes.c.session_id == session_id, sa.exists().where(finished)
                )
            )
            connection.execute(
                self.executions.delete().where(
                    self.executions.c.session_id == session_id,
                    sa.exists().where(finished),
                )
            )
            result = connection.execute(table.delete().where(finished))
            if result.rowcount != 1:
                raise PlannerConflict("Only an existing finished session can be reset.")

    @staticmethod
    def _record_values(target: RowMapping, record: ExecutionRecord) -> dict[str, object]:
        values = record.model_dump(mode="json", exclude={"guided_progress"})
        progress = record.guided_progress
        if progress is None:
            return values
        if target.guided_progress is None:
            raise InvalidPlan("This exercise has no guided scenario.")
        saved = GuidedProgress.model_validate(target.guided_progress)
        if (progress.scenario, progress.version) != (saved.scenario, saved.version):
            raise InvalidPlan("The guided scenario does not match this execution.")
        updated = progress.model_copy(update={"revision": progress.revision + 1})
        if progress.revision != saved.revision:
            # A request can be retried after its write committed and the response was lost.
            if updated == saved and all(target[key] == value for key, value in values.items()):
                return {}
            raise PlannerConflict("Guided progress changed in another request.")
        values["guided_progress"] = updated.model_dump(mode="json")
        return values

    def save_record(self, session_id: UUID, exercise_id: UUID, record: ExecutionRecord) -> None:
        table = self.executions
        with write_transaction(self.engine) as connection:
            target = (
                connection.execute(
                    table.select().where(
                        table.c.session_id == session_id,
                        table.c.exercise_id == exercise_id,
                        table.c.status == "unfinished",
                        sa.exists().where(
                            self.sessions.c.id == session_id,
                            self.sessions.c.status == "in_progress",
                        ),
                    )
                )
                .mappings()
                .one_or_none()
            )
            if target is None:
                raise PlannerConflict("The exercise is no longer editable.")
            values = self._record_values(target, record)
            if values:
                self._set_exercise(connection, target, **values)

    def recover(self) -> None:
        table = self.sessions
        with write_transaction(self.engine) as connection:
            connection.execute(
                table.update()
                .where(table.c.anchor_ms.is_not(None))
                .values(anchor_ms=None, presence_until_ms=None, revision=table.c.revision + 1)
            )

    def keep_alive(self, session_id: UUID) -> None:
        table = self.sessions
        with write_transaction(self.engine) as connection:
            # Acquire the write lock before reading the clock or extending the deadline.
            connection.execute(table.update().where(sa.false()).values(revision=1))
            now = self.clock()
            connection.execute(
                table.update()
                .where(
                    table.c.id == session_id,
                    table.c.anchor_ms.is_not(None),
                    table.c.presence_until_ms > now,
                )
                .values(presence_until_ms=now + PRESENCE_GRACE_MS)
            )

    def checkpoint(self, *, pause: bool = False) -> None:
        table = self.sessions
        with write_transaction(self.engine) as connection:
            row = (
                connection.execute(
                    table.update()
                    .where(table.c.anchor_ms.is_not(None))
                    .values(anchor_ms=table.c.anchor_ms)
                    .returning(*table.c)
                )
                .mappings()
                .one_or_none()
            )
            if row is not None:
                current = self._pending(self._exercises(connection, row.id))[0]
                now = self.clock()
                self._settle(connection, row, current, now)
                pause = pause or now >= row.presence_until_ms
                self._set_session(
                    connection,
                    row.id,
                    anchor_ms=None if pause else now,
                    presence_until_ms=None if pause else row.presence_until_ms,
                    revision=row.revision + int(pause),
                )
