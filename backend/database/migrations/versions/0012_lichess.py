"""Persist Lichess confirmation, stream checkpoints, review and suppression."""

import sqlalchemy as sa
from alembic import op

revision = "0012_lichess"
down_revision = "0011_chess_com"
branch_labels = None
depends_on = None

GAME_ID_CHECK = "length(external_id) = 8 AND external_id NOT GLOB '*[^A-Za-z0-9]*'"


def upgrade() -> None:
    op.create_table(
        "lichess_account",
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("user_profile.id"), primary_key=True),
        sa.Column("generation", sa.Uuid(), nullable=False),
        sa.Column("player_id", sa.Text(), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("created_at_ms", sa.Integer(), nullable=False),
        sa.Column("confirmed_at", sa.Integer(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "length(player_id) BETWEEN 1 AND 64 AND length(username) BETWEEN 1 AND 64"
        ),
        sa.CheckConstraint("typeof(created_at_ms) = 'integer' AND created_at_ms >= 0"),
        sa.CheckConstraint("json_type(filters) = 'object' AND json_type(state) = 'object'"),
    )
    op.create_table(
        "lichess_review",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("user_profile.id"), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("game", sa.JSON(none_as_null=True)),
        sa.Column("observation", sa.JSON(none_as_null=True)),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.UniqueConstraint("profile_id", "external_id", "fingerprint"),
        sa.CheckConstraint(GAME_ID_CHECK),
        sa.CheckConstraint(
            "reason IN ('ambiguous', 'metadata_conflict', 'identity_conflict', 'provider_conflict')"
        ),
        sa.CheckConstraint("resolution IN ('linked', 'kept', 'skipped')"),
    )
    op.create_index("lichess_pending", "lichess_review", ["profile_id", "resolution", "created_at"])
    op.create_table(
        "lichess_suppression",
        sa.Column("external_id", sa.Text(), primary_key=True),
        sa.Column("username", sa.Text()),
        sa.Column("player_id", sa.Text()),
        sa.Column("account_created_at_ms", sa.Integer()),
        sa.Column("deleted_at", sa.Integer(), nullable=False),
        sa.CheckConstraint(GAME_ID_CHECK),
    )
    op.execute("""
        CREATE TRIGGER lichess_record_deletion BEFORE DELETE ON game
        BEGIN
            INSERT INTO lichess_suppression
                (external_id, username, player_id, account_created_at_ms, deleted_at)
            SELECT external_id, source_account,
                   json_extract(source_metadata, '$.player_id'),
                   json_extract(source_metadata, '$.account_created_at_ms'),
                   unixepoch()
            FROM game_source WHERE game_id = OLD.id AND provider = 'lichess'
            ON CONFLICT (external_id) DO UPDATE SET
                username = excluded.username, player_id = excluded.player_id,
                account_created_at_ms = excluded.account_created_at_ms,
                deleted_at = excluded.deleted_at;
            DELETE FROM lichess_review WHERE external_id IN (
                SELECT external_id FROM game_source
                WHERE game_id = OLD.id AND provider = 'lichess'
            );
        END
    """)


def downgrade() -> None:
    bind = op.get_bind()
    for table in ("lichess_account", "lichess_review", "lichess_suppression"):
        if bind.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Cannot downgrade while Lichess synchronization records exist.")
    if bind.exec_driver_sql("SELECT 1 FROM game_source WHERE provider = 'lichess' LIMIT 1").first():
        raise RuntimeError("Cannot downgrade while Lichess games exist.")
    op.execute("DROP TRIGGER lichess_record_deletion")
    for table in ("lichess_suppression", "lichess_review", "lichess_account"):
        op.drop_table(table)
