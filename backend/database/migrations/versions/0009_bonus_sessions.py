"""Allow independent bonus missions in the shared session table."""

import sqlalchemy as sa
from alembic import op

revision = "0009_bonus_sessions"
down_revision = "0008_calendar_history"
branch_labels = None
depends_on = None

DEPENDENTS = ("exercise_execution", "session_history_change")


def _rebuild(*, bonus: bool) -> None:
    connection = op.get_bind()
    definitions = {}
    for table in DEPENDENTS:
        definitions[table] = (
            connection.execute(
                sa.text(
                    "SELECT sql FROM sqlite_master WHERE tbl_name = :table AND sql IS NOT NULL "
                    "ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END"
                ),
                {"table": table},
            )
            .scalars()
            .all()
        )
        op.execute(f"CREATE TEMP TABLE saved_{table} AS SELECT * FROM {table}")
        op.drop_table(table)

    # Alembic does not copy unnamed SQLite CHECK constraints in batch mode.
    checks = (
        sa.CheckConstraint("status IN ('in_progress', 'completed', 'partial')"),
        sa.CheckConstraint("budget_minutes > 0 AND planned_minutes > 0 AND revision >= 1"),
        sa.CheckConstraint("(status = 'in_progress') = (finished_at IS NULL)"),
        sa.CheckConstraint("status = 'in_progress' OR anchor_ms IS NULL"),
    )
    with op.batch_alter_table("training_session", recreate="always", table_args=checks) as batch:
        batch.alter_column("version_id", existing_type=sa.Uuid(), nullable=bonus)
        if bonus:
            batch.add_column(sa.Column("kind", sa.Text(), nullable=False, server_default="regular"))
            batch.create_check_constraint(
                "session_kind",
                "(kind = 'regular' AND version_id IS NOT NULL) OR "
                "(kind = 'bonus' AND version_id IS NULL)",
            )
        else:
            batch.drop_constraint("session_kind", type_="check")
            batch.drop_column("kind")

    for table in DEPENDENTS:
        for definition in definitions[table]:
            connection.exec_driver_sql(definition)
        op.execute(f"INSERT INTO {table} SELECT * FROM saved_{table}")
        op.execute(f"DROP TABLE saved_{table}")


def upgrade() -> None:
    _rebuild(bonus=True)


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM training_session WHERE kind = 'bonus')")
    ):
        raise RuntimeError("Cannot downgrade while bonus sessions exist.")
    op.execute("""
        UPDATE session_history_change
        SET "before" = json_remove("before", '$.kind'),
            "after" = json_remove("after", '$.kind')
    """)
    _rebuild(bonus=False)
