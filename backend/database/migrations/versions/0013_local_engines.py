"""Persist local Stockfish identity and explicit selection."""

import sqlalchemy as sa
from alembic import op

revision = "0013_local_engines"
down_revision = "0012_lichess"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "engine_installation",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("reported_version", sa.Text()),
        sa.Column("author", sa.Text()),
        sa.Column("release_tag", sa.Text()),
        sa.Column("release_version", sa.Text()),
        sa.Column("variant", sa.Text()),
        sa.Column("source_url", sa.Text()),
        sa.Column("asset_sha256", sa.Text()),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("installed_at", sa.Integer()),
        sa.Column("validated_at", sa.Integer(), nullable=False),
        sa.Column("needs_validation", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("origin", "path", "sha256"),
        sa.CheckConstraint("length(path) BETWEEN 1 AND 4096 AND length(name) BETWEEN 1 AND 250"),
        sa.CheckConstraint("needs_validation IN (0, 1) AND validated_at >= 0"),
        sa.CheckConstraint("length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'"),
        sa.CheckConstraint(
            "asset_sha256 IS NULL OR "
            "(length(asset_sha256) = 64 AND asset_sha256 NOT GLOB '*[^0-9a-f]*')"
        ),
        sa.CheckConstraint(
            "(origin = 'external' AND substr(path,1,1) = '/' AND release_tag IS NULL "
            "AND release_version IS NULL AND variant IS NULL AND source_url IS NULL "
            "AND asset_sha256 IS NULL AND installed_at IS NULL) OR "
            "(origin = 'managed' AND release_tag IS NOT NULL AND release_version IS NOT NULL "
            "AND variant IS NOT NULL AND source_url IS NOT NULL AND installed_at >= 0 "
            "AND installed_at IS NOT NULL AND path = release_tag || '/' || variant || '/stockfish')"
        ),
    )
    op.create_table(
        "engine_selection",
        sa.Column("singleton", sa.Integer(), primary_key=True),
        sa.Column(
            "installation_id", sa.Uuid(), sa.ForeignKey("engine_installation.id"), nullable=False
        ),
        sa.CheckConstraint("singleton = 1"),
    )


def downgrade() -> None:
    if op.get_bind().exec_driver_sql("SELECT 1 FROM engine_installation LIMIT 1").first():
        raise RuntimeError("Cannot downgrade while local engine metadata exists.")
    op.drop_table("engine_selection")
    op.drop_table("engine_installation")
