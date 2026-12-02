"""Add revisioned manual training plans and exercise templates."""

import sqlalchemy as sa
from alembic import op

revision = "0004_planner"
down_revision = "0003_library"
branch_labels = None
depends_on = None


def key(name: str = "id") -> sa.Column[object]:
    return sa.Column(name, sa.Uuid(), primary_key=True)


def reference(name: str, table: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def versioned_child(name: str, *columns: sa.Column[object] | sa.Constraint) -> None:
    op.create_table(
        name,
        key("version_id"),
        key(),
        sa.ForeignKeyConstraint(["version_id"], ["training_plan_version.id"]),
        *columns,
    )


def upgrade() -> None:
    op.create_table(
        "training_plan",
        key(),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.CheckConstraint("revision >= 1"),
        sa.CheckConstraint("status IN ('inactive', 'active', 'archived')"),
    )
    op.create_index(
        "single_active_training_plan",
        "training_plan",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "training_plan_version",
        key(),
        reference("plan_id", "training_plan"),
        reference("campaign_id", "campaign", nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.CheckConstraint("starts_on <= ends_on"),
        sa.UniqueConstraint("plan_id", "revision"),
    )
    versioned_child(
        "training_phase",
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.CheckConstraint("starts_on <= ends_on"),
        sa.UniqueConstraint("version_id", "position"),
    )
    versioned_child(
        "weekly_plan",
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id", "phase_id"], ["training_phase.version_id", "training_phase.id"]
        ),
        sa.UniqueConstraint("version_id", "phase_id", "starts_on"),
    )
    versioned_child(
        "daily_mission",
        sa.Column("week_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("adjusted_minutes", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["version_id", "week_id"], ["weekly_plan.version_id", "weekly_plan.id"]
        ),
        sa.CheckConstraint("adjusted_minutes BETWEEN 1 AND 1440"),
        sa.UniqueConstraint("version_id", "day"),
    )
    op.create_table(
        "exercise_template",
        key(),
        reference("resource_id", "resource", nullable=True),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("built_in", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("archived", sa.Boolean(create_constraint=True), nullable=False),
        sa.CheckConstraint("revision >= 1"),
    )
    versioned_child(
        "scheduled_exercise",
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        reference("template_id", "exercise_template", nullable=True),
        reference("resource_id", "resource", nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("confirm_access", sa.Boolean(create_constraint=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id", "mission_id"], ["daily_mission.version_id", "daily_mission.id"]
        ),
        sa.UniqueConstraint("version_id", "mission_id", "position"),
    )


def downgrade() -> None:
    for name in (
        "scheduled_exercise",
        "exercise_template",
        "daily_mission",
        "weekly_plan",
        "training_phase",
        "training_plan_version",
        "training_plan",
    ):
        op.drop_table(name)
