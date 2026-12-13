"""Record reusable engine observations and explicit fresh jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0020_evidence_reuse"
down_revision = "0019_standard_pending"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "analysis_job", sa.Column("fresh", sa.Boolean, nullable=False, server_default="0")
    )
    op.add_column("analysis_position", sa.Column("search_protocol", sa.String))
    op.add_column("analysis_position", sa.Column("reuse_lookup_us", sa.Integer))
    op.add_column("analysis_position", sa.Column("reuse_origin", sa.JSON))


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM analysis_position WHERE search_protocol IS NOT NULL)"
            " OR EXISTS (SELECT 1 FROM analysis_job WHERE fresh)"
        )
    ):
        raise RuntimeError("Cannot discard recorded search identities or fresh job settings.")
    for name in ("reuse_origin", "reuse_lookup_us", "search_protocol"):
        op.drop_column("analysis_position", name)
    op.drop_column("analysis_job", "fresh")
