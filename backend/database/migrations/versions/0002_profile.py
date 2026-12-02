"""Add local single-player configuration."""

import sqlalchemy as sa
from alembic import op

revision = "0002_profile"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def profile_key() -> sa.Column[object]:
    return sa.Column(
        "profile_id", sa.Uuid(), sa.ForeignKey("user_profile.id"), nullable=False, unique=True
    )


def upgrade() -> None:
    op.create_table(
        "user_profile",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slot", sa.Integer(), nullable=False, unique=True),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("chess_com_username", sa.String(64)),
        sa.Column("rating", sa.Integer()),
        sa.CheckConstraint("slot = 1", name="single_profile"),
        sa.CheckConstraint(
            "length(trim(display_name)) BETWEEN 1 AND 80", name="display_name_length"
        ),
        sa.CheckConstraint("rating IS NULL OR rating BETWEEN 1 AND 9999", name="rating_range"),
    )
    op.create_table(
        "training_availability",
        sa.Column("id", sa.Uuid(), primary_key=True),
        profile_key(),
        sa.Column("weekday_mask", sa.Integer(), nullable=False),
        sa.Column("session_minutes", sa.Integer(), nullable=False),
        sa.CheckConstraint("weekday_mask BETWEEN 1 AND 127", name="weekday_mask_range"),
        sa.CheckConstraint("session_minutes BETWEEN 1 AND 1440", name="session_minutes_range"),
    )
    op.create_table(
        "settings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        profile_key(),
        sa.Column("onboarding_completed", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("revision >= 1", name="positive_revision"),
    )
    op.create_table(
        "campaign",
        sa.Column("id", sa.Uuid(), primary_key=True),
        profile_key(),
        sa.Column("active", sa.Boolean(create_constraint=True), nullable=False),
        sa.Column("goal", sa.String(240), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("time_control", sa.String(40), nullable=False),
        sa.CheckConstraint("length(trim(goal)) BETWEEN 1 AND 240", name="campaign_goal_length"),
        sa.CheckConstraint(
            "length(trim(time_control)) BETWEEN 1 AND 40", name="time_control_length"
        ),
    )


def downgrade() -> None:
    for name in ("campaign", "settings", "training_availability", "user_profile"):
        op.drop_table(name)
