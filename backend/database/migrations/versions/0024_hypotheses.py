"""Add local training hypotheses and their decision history."""

from alembic import op

revision = "0024_hypotheses"
down_revision = "0023_clock_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE training_hypothesis (
        id INTEGER PRIMARY KEY,
        category TEXT NOT NULL,
        scope_key TEXT NOT NULL,
        explanation_key TEXT NOT NULL,
        UNIQUE (category, scope_key, explanation_key)
    )""")
    op.execute("""CREATE TABLE hypothesis_revision (
        hypothesis_id INTEGER NOT NULL REFERENCES training_hypothesis(id),
        number INTEGER NOT NULL CHECK (number > 0),
        content TEXT NOT NULL CHECK (json_valid(content)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (hypothesis_id, number)
    )""")
    op.execute("""CREATE TABLE hypothesis_evidence (
        id INTEGER PRIMARY KEY,
        game_id TEXT NOT NULL,
        ply INTEGER NOT NULL CHECK (ply >= 0),
        game_revision INTEGER NOT NULL CHECK (game_revision >= 0),
        snapshot TEXT NOT NULL CHECK (json_valid(snapshot)),
        UNIQUE (game_id, ply, game_revision, snapshot),
        UNIQUE (id, game_id, ply)
    )""")
    op.execute("""CREATE TABLE hypothesis_revision_evidence (
        hypothesis_id INTEGER NOT NULL,
        number INTEGER NOT NULL,
        game_id TEXT NOT NULL,
        ply INTEGER NOT NULL,
        evidence_id INTEGER NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('support', 'counter')),
        PRIMARY KEY (hypothesis_id, number, game_id, ply),
        FOREIGN KEY (hypothesis_id, number) REFERENCES hypothesis_revision(hypothesis_id, number),
        FOREIGN KEY (evidence_id, game_id, ply) REFERENCES hypothesis_evidence(id, game_id, ply)
    )""")
    op.execute("""CREATE TABLE hypothesis_alternative (
        hypothesis_id INTEGER NOT NULL,
        number INTEGER NOT NULL,
        alternative_id INTEGER NOT NULL REFERENCES training_hypothesis(id),
        CHECK (alternative_id <> hypothesis_id),
        PRIMARY KEY (hypothesis_id, number, alternative_id),
        FOREIGN KEY (hypothesis_id, number) REFERENCES hypothesis_revision(hypothesis_id, number)
    )""")


def downgrade() -> None:
    if op.get_bind().exec_driver_sql("SELECT 1 FROM training_hypothesis LIMIT 1").first():
        raise ValueError("Downgrade would discard training hypothesis history.")
    for table in (
        "hypothesis_alternative",
        "hypothesis_revision_evidence",
        "hypothesis_evidence",
        "hypothesis_revision",
        "training_hypothesis",
    ):
        op.drop_table(table)
