from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.engine import RowMapping

from backend.modules.planner.models import TrainingPlan
from backend.modules.planner.rules import InvalidPlan, base_minutes, missions
from backend.modules.profile.schema import TrainingSchedule


class CalendarSchedule:
    def __init__(self, engine: sa.Engine, metadata: sa.MetaData) -> None:
        self.missions = sa.Table("calendar_mission", metadata, autoload_with=engine)
        self.moves = sa.Table("calendar_move", metadata, autoload_with=engine)
        self.sessions = sa.Table("training_session", metadata, autoload_with=engine)
        self.changes = sa.Table("session_history_change", metadata, autoload_with=engine)

    def publish(
        self,
        connection: sa.Connection,
        previous: TrainingPlan | None,
        plan: TrainingPlan,
        version: RowMapping,
        previous_version: UUID | None,
        schedule: TrainingSchedule,
        today: date,
    ) -> None:
        if plan.status != "active" and (previous is None or previous.status != "active"):
            return
        table = self.missions
        old_dates = {mission.id: mission.day for mission in missions(previous)} if previous else {}
        new_missions = missions(plan)
        if previous and previous.status == "active" and plan.status == "active":
            for mission in new_missions:
                source = old_dates.get(mission.id)
                if source is None or source == mission.day:
                    continue
                monday = mission.day - timedelta(days=mission.day.weekday())
                week = [monday + timedelta(days=index) for index in range(7)]
                planned = {item.day: item for item in new_missions if item.day in week}
                budget = sum(
                    (planned[day].adjusted_minutes if day in planned else None)
                    or base_minutes(schedule, day)
                    for day in week
                )
                if sum(item.planned_minutes for item in planned.values()) > budget:
                    raise InvalidPlan("The destination week exceeds its approved budget.")
                if mission.day < today:
                    if source >= today or connection.scalar(
                        sa.select(
                            sa.exists().where(
                                table.c.day == source, table.c.mission_id == mission.id
                            )
                        )
                    ):
                        raise InvalidPlan("Choose today or a future date for rescheduling.")
                    continue
                original_version = connection.scalar(
                    table.delete()
                    .where(table.c.day == source, table.c.mission_id == mission.id)
                    .returning(table.c.version_id)
                )
                connection.execute(
                    self.moves.insert().values(
                        version_id=original_version or previous_version or version.id,
                        mission_id=mission.id,
                        source=source,
                        destination=mission.day,
                        recorded_at=datetime.now(UTC).isoformat(),
                    )
                )
        connection.execute(table.delete().where(table.c.day >= today))
        if plan.status == "active":
            for mission in new_missions:
                if mission.day < today:
                    continue
                connection.execute(
                    table.insert().values(
                        day=mission.day,
                        version_id=version.id,
                        mission_id=mission.id,
                        budget_minutes=mission.adjusted_minutes
                        or base_minutes(schedule, mission.day)
                        or mission.planned_minutes,
                    )
                )
