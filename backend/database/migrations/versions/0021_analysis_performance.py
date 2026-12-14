"""Store bounded performance aggregates alongside analysis checkpoints."""

import sqlalchemy as sa
from alembic import op

revision = "0021_analysis_performance"
down_revision = "0020_evidence_reuse"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analysis_job", sa.Column("performance_key", sa.String))
    op.add_column("analysis_job", sa.Column("performance", sa.JSON))
    op.add_column("analysis_job", sa.Column("ready_at_ms", sa.Integer))
    op.add_column("analysis_job", sa.Column("standard_total", sa.Integer))
    op.execute(
        "UPDATE analysis_job SET standard_total = 1 + "
        "(SELECT count(*) FROM game_move WHERE game_id = analysis_job.game_id), "
        "ready_at_ms = CASE WHEN status = 'queued' THEN updated_at_ms END"
    )
    op.create_index(
        "analysis_job_performance", "analysis_job", ["performance_key", "status", "sequence"]
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM analysis_job WHERE performance IS NOT NULL)")
    ):
        raise RuntimeError("Cannot discard recorded analysis performance.")
    op.drop_index("analysis_job_performance", table_name="analysis_job")
    for name in ("standard_total", "ready_at_ms", "performance", "performance_key"):
        op.drop_column("analysis_job", name)
