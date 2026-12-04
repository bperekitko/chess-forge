"""Add browser presence and distinguish adjusted countdowns."""

import sqlalchemy as sa
from alembic import op

revision = "0007_session_presence"
down_revision = "0006_training_session"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("training_session", sa.Column("presence_until_ms", sa.BigInteger()))
    op.add_column(
        "exercise_execution",
        sa.Column("duration_revision", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("exercise_execution", "duration_revision")
    op.drop_column("training_session", "presence_until_ms")
