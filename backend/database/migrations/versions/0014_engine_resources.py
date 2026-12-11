"""Store engine resource preferences and completed benchmark history."""

import sqlalchemy as sa
from alembic import op

revision = "0014_engine_resources"
down_revision = "0013_local_engines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "engine_resource_settings",
        sa.Column("singleton", sa.Integer(), primary_key=True),
        sa.Column("profile", sa.Text(), nullable=False),
        sa.Column("threads", sa.Integer()),
        sa.Column("hash_mib", sa.Integer()),
        sa.CheckConstraint("singleton = 1"),
        sa.CheckConstraint("profile IN ('eco', 'balanced', 'performance', 'maximum', 'custom')"),
        sa.CheckConstraint(
            "(threads IS NOT NULL AND threads BETWEEN 1 AND 1024 "
            "AND hash_mib IS NOT NULL AND hash_mib BETWEEN 1 AND 1048576) OR "
            "(profile != 'custom' AND threads IS NULL AND hash_mib IS NULL)"
        ),
    )
    op.create_table(
        "engine_benchmark",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("measured_at", sa.Integer(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.CheckConstraint("measured_at >= 0 AND json_valid(result)"),
    )
    op.create_index("ix_engine_benchmark_date", "engine_benchmark", ["measured_at", "id"])


def downgrade() -> None:
    connection = op.get_bind()
    for table in ("engine_benchmark", "engine_resource_settings"):
        if connection.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Cannot downgrade while engine resource data exists.")
    op.drop_table("engine_benchmark")
    op.drop_table("engine_resource_settings")
