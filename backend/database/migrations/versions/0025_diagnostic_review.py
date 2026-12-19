"""Add revision-bound diagnostic validation and intervention review."""

from alembic import op

revision = "0025_diagnostic_review"
down_revision = "0024_hypotheses"
branch_labels = None
depends_on = None

TABLES = ("diagnostic_validation", "training_intervention")


def upgrade() -> None:
    op.execute("""ALTER TABLE hypothesis_evidence ADD COLUMN position_inventory TEXT
                  CHECK (json_valid(position_inventory))""")
    for table in TABLES:
        op.execute(f"""CREATE TABLE {table} (
            id TEXT PRIMARY KEY NOT NULL,
            hypothesis_id INTEGER NOT NULL,
            number INTEGER NOT NULL,
            definition TEXT NOT NULL CHECK (json_valid(definition)),
            assessment TEXT CHECK (json_valid(assessment)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            assessed_at TEXT,
            CHECK ((assessment IS NULL) = (assessed_at IS NULL)),
            FOREIGN KEY (hypothesis_id, number)
                REFERENCES hypothesis_revision(hypothesis_id, number)
        )""")
        op.create_index(f"{table}_revision", table, ["hypothesis_id", "number"])


def downgrade() -> None:
    bind = op.get_bind()
    if any(bind.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() for table in TABLES):
        raise ValueError("Downgrade would discard diagnostic or intervention history.")
    if bind.exec_driver_sql(
        "SELECT 1 FROM hypothesis_revision"
        " WHERE json_extract(content, '$.validation_id') IS NOT NULL"
    ).first():
        raise ValueError("Downgrade would discard confirmation provenance.")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_column("hypothesis_evidence", "position_inventory")
