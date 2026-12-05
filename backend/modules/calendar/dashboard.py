from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

import sqlalchemy as sa

from backend.modules.calendar.models import Activity
from backend.modules.calendar.service import DailyActivity, TrainingCalendar
from backend.modules.planner.models import CalendarDate, Model


class ActivityDay(Model):
    day: CalendarDate
    state: Activity


class MissionProgress(Model):
    scheduled: int = 0
    completed: int = 0


class Dashboard(Model):
    today: CalendarDate
    current_streak: int
    longest_streak: int
    perfect_weeks: int
    week: MissionProgress
    month: MissionProgress
    week_budget_minutes: int
    week_credited_minutes: int
    active_ms: int
    lifetime_sessions: int
    week_days: list[ActivityDay]
    year_days: list[ActivityDay]


@dataclass
class Obligation:
    mission_id: UUID
    original: date
    destination: date
    left_week: bool = False


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _moves(calendar: TrainingCalendar, connection: sa.Connection) -> list[Obligation]:
    table = calendar.store.moves
    chains: dict[UUID, Obligation] = {}
    obligations = []
    for row in connection.execute(table.select().order_by(table.c.id)).mappings():
        chain = chains.get(row.mission_id)
        if chain is None or chain.destination != row.source:
            chain = Obligation(row.mission_id, row.source, row.source)
            chains[row.mission_id] = chain
            obligations.append(chain)
        chain.destination = row.destination
        chain.left_week |= monday(chain.original) != monday(row.destination)
    return obligations


def _failed_origins(
    obligations: list[Obligation], days: dict[date, DailyActivity], today: date
) -> set[date]:
    failures = set()
    for obligation in obligations:
        if obligation.original >= today:
            continue
        if obligation.left_week:
            failures.add(obligation.original)
            continue
        destination = days[obligation.destination]
        session = destination.finished.get(obligation.mission_id)
        if session is not None and session.status == "completed":
            continue
        if (
            session is None
            and obligation.destination >= today
            and destination.scheduled_id == obligation.mission_id
        ):
            continue
        failures.add(obligation.original)
    return failures


def _streaks(days: dict[date, DailyActivity], failures: set[date], today: date) -> tuple[int, int]:
    current = longest = 0
    for day, activity in days.items():
        if day > today:
            break
        item = activity.calendar
        if (
            day in failures
            or item.state == "missed"
            or (item.state == "partial" and 2 * item.credited_minutes < item.budget_minutes)
        ):
            current = 0
        if item.state == "completed" and not (item.bonus_only and day in failures):
            current += 1
            longest = max(longest, current)
    return current, longest


def dashboard(calendar: TrainingCalendar) -> Dashboard:
    today = calendar.sessions.today()
    week_start = monday(today)
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    year_end = today.replace(month=12, day=31)
    week_end = week_start + timedelta(days=6)
    with calendar.engine.connect() as connection:
        obligations = _moves(calendar, connection)
        start = min(week_start, year_start)
        for table in (calendar.store.missions, calendar.sessions.sessions, calendar.store.changes):
            first = connection.scalar(sa.select(sa.func.min(table.c.day)))
            if first is not None:
                start = min(start, first)
        for obligation in obligations:
            start = min(start, obligation.original, obligation.destination)
        # Same-week chains can end in the following calendar year.
        end = max(year_end, week_end)
        days = {item.calendar.day: item for item in calendar.days(connection, start, end, today)}

    current, longest = _streaks(days, _failed_origins(obligations, days, today), today)
    weeks: dict[date, MissionProgress] = {}
    month = MissionProgress()
    week_days = []
    year_days = []
    week_budget = week_credit = active_ms = lifetime_sessions = 0
    for day, item in days.items():
        if day <= today:
            active_ms += item.calendar.active_ms
            lifetime_sessions += item.finished_count
        if week_start <= day <= week_end:
            week_days.append(ActivityDay(day=day, state=item.calendar.state))
            week_budget += item.scheduled_budget
            week_credit += item.scheduled_credit
        if year_start <= day <= year_end:
            year_days.append(ActivityDay(day=day, state=item.calendar.state))
        if item.scheduled_id is None:
            continue
        progress = weeks.setdefault(monday(day), MissionProgress())
        progress.scheduled += 1
        progress.completed += item.scheduled_completed
        if month_start <= day <= today:
            month.scheduled += 1
            month.completed += item.scheduled_completed

    return Dashboard(
        today=today,
        current_streak=current,
        longest_streak=longest,
        perfect_weeks=sum(
            start < week_start and progress.completed == progress.scheduled
            for start, progress in weeks.items()
        ),
        week=weeks.get(week_start, MissionProgress()),
        month=month,
        week_budget_minutes=week_budget,
        week_credited_minutes=week_credit,
        active_ms=active_ms,
        lifetime_sessions=lifetime_sessions,
        week_days=week_days,
        year_days=year_days,
    )
