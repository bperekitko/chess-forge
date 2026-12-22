"""Store guided exercise progress with each execution."""

import sqlalchemy as sa
from alembic import op

revision = "0027_guided_training"
down_revision = "0026_weakness_refresh"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exercise_execution", sa.Column("guided_progress", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("exercise_execution", "guided_progress")
