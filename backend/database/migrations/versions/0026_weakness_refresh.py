"""Persist weakness refresh snapshots and user-approved priority changes."""

from alembic import op

revision = "0026_weakness_refresh"
down_revision = "0025_diagnostic_review"
branch_labels = None
depends_on = None

TABLES = ("active_training_priority", "training_priority_proposal", "weakness_refresh")


def upgrade() -> None:
    op.execute("""CREATE TABLE weakness_refresh (
        id INTEGER PRIMARY KEY,
        scope TEXT NOT NULL CHECK (json_valid(scope)),
        signature TEXT NOT NULL,
        content TEXT NOT NULL CHECK (json_valid(content)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    op.create_index("weakness_refresh_scope", "weakness_refresh", ["scope", "id"])
    op.execute("""CREATE TABLE training_priority_proposal (
        id TEXT PRIMARY KEY NOT NULL,
        hypothesis_id INTEGER NOT NULL,
        number INTEGER NOT NULL,
        content TEXT NOT NULL CHECK (json_valid(content)),
        refresh_id INTEGER REFERENCES weakness_refresh(id),
        decision TEXT CHECK (decision IN ('approved', 'rejected')),
        review TEXT CHECK (json_valid(review)),
        approval_number INTEGER UNIQUE CHECK (approval_number > 0),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TEXT,
        CHECK ((decision IS NULL) = (review IS NULL)),
        CHECK ((decision IS NULL) = (reviewed_at IS NULL)),
        CHECK ((decision IS 'approved') = (approval_number IS NOT NULL)),
        FOREIGN KEY (hypothesis_id, number) REFERENCES hypothesis_revision(hypothesis_id, number)
    )""")
    op.create_index(
        "priority_proposal_hypothesis", "training_priority_proposal", ["hypothesis_id", "number"]
    )
    op.execute("""CREATE TABLE active_training_priority (
        slot INTEGER PRIMARY KEY CHECK (slot BETWEEN 1 AND 3),
        hypothesis_id INTEGER NOT NULL UNIQUE REFERENCES training_hypothesis(id),
        approval_number INTEGER NOT NULL UNIQUE REFERENCES
            training_priority_proposal(approval_number),
        level TEXT NOT NULL CHECK (level IN ('high', 'medium', 'low'))
    )""")


def downgrade() -> None:
    if any(
        op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first() for table in TABLES
    ):
        raise ValueError("Downgrade would discard weakness refresh or priority history.")
    for table in TABLES:
        op.drop_table(table)
