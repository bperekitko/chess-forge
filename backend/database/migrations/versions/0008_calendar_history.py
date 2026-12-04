"""Preserve calendar scheduling and append historical session changes."""

import sqlalchemy as sa
from alembic import op

revision = "0008_calendar_history"
down_revision = "0007_session_presence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_mission",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("budget_minutes", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id", "mission_id"], ["daily_mission.version_id", "daily_mission.id"]
        ),
        sa.CheckConstraint("budget_minutes > 0"),
    )
    op.create_table(
        "calendar_move",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Date(), nullable=False),
        sa.Column("destination", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id", "mission_id"], ["daily_mission.version_id", "daily_mission.id"]
        ),
        sa.CheckConstraint("source != destination"),
    )
    op.create_table(
        "session_history_change",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("training_session.id")),
        sa.Column("manual_id", sa.Uuid()),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("before", sa.JSON(none_as_null=True)),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.CheckConstraint("(session_id IS NULL) != (manual_id IS NULL)"),
    )
    op.create_index("history_session", "session_history_change", ["session_id"])
    op.create_index("history_day", "session_history_change", ["day"])

    # Earlier revisions did not record activation intervals. Seed from the evidence that exists.
    op.execute("""
        INSERT INTO calendar_mission (day, version_id, mission_id, budget_minutes)
        SELECT day, version_id, mission_id, budget_minutes
        FROM (
            SELECT *, row_number() OVER (
                PARTITION BY day ORDER BY started_at DESC, id DESC
            ) AS position FROM training_session
        ) WHERE position = 1
        """)
    op.execute("""
        INSERT INTO calendar_mission (day, version_id, mission_id, budget_minutes)
        SELECT m.day, m.version_id, m.id, coalesce(
            m.adjusted_minutes,
            (SELECT session_minutes FROM training_availability
             WHERE weekday_mask & (1 << ((CAST(strftime('%w', m.day) AS INTEGER) + 6) % 7))),
            (SELECT sum(json_extract(e.definition, '$.minutes')) FROM scheduled_exercise e
             WHERE e.version_id = m.version_id AND e.mission_id = m.id)
        )
        FROM daily_mission m
        JOIN training_plan_version v ON v.id = m.version_id
        JOIN training_plan p ON p.id = v.plan_id AND p.revision = v.revision
        WHERE p.status = 'active'
        ON CONFLICT(day) DO UPDATE SET
            version_id = excluded.version_id,
            mission_id = excluded.mission_id,
            budget_minutes = excluded.budget_minutes
        WHERE excluded.day >= date('now', 'localtime')
        """)


def downgrade() -> None:
    for name in ("session_history_change", "calendar_move", "calendar_mission"):
        op.drop_table(name)
