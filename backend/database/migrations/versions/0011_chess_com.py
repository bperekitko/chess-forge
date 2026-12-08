"""Persist Chess.com configuration, reconciliation state, reviews and deletions."""

import sqlalchemy as sa
from alembic import op

revision = "0011_chess_com"
down_revision = "0010_game_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chess_com_account",
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("user_profile.id"), primary_key=True),
        sa.Column("generation", sa.Uuid(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("confirmed_at", sa.Integer(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.CheckConstraint("player_id > 0 AND length(username) BETWEEN 1 AND 64"),
        sa.CheckConstraint("json_type(filters) = 'object' AND json_type(state) = 'object'"),
    )
    op.create_table(
        "chess_com_archive",
        sa.Column(
            "profile_id",
            sa.Uuid(),
            sa.ForeignKey("chess_com_account.profile_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("month", sa.Text(), primary_key=True),
        sa.Column("checked_at", sa.Integer(), nullable=False),
        sa.Column("fresh_until", sa.Integer(), nullable=False),
        sa.Column("etag", sa.Text()),
        sa.Column("modified", sa.Text()),
        sa.CheckConstraint("month GLOB '[0-9][0-9][0-9][0-9]/[0-9][0-9]'"),
    )
    op.create_table(
        "chess_com_review",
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
        sa.CheckConstraint(
            "reason IN ('ambiguous', 'metadata_conflict', 'identity_conflict', 'provider_conflict')"
        ),
        sa.CheckConstraint("resolution IN ('linked', 'kept', 'skipped')"),
    )
    op.create_index(
        "chess_com_pending", "chess_com_review", ["profile_id", "resolution", "created_at"]
    )
    op.create_table(
        "chess_com_suppression",
        sa.Column("external_id", sa.Text(), primary_key=True),
        sa.Column("username", sa.Text()),
        sa.Column("month", sa.Text()),
        sa.Column("deleted_at", sa.Integer(), nullable=False),
    )
    op.create_index("game_source_url", "game_source", ["source_url"])
    for column, tag in (("chess_com_pgn_link", "Link"), ("chess_com_pgn_site", "Site")):
        op.add_column(
            "game_source",
            sa.Column(
                column,
                sa.Text(),
                sa.Computed(
                    "CASE WHEN json_valid(source_metadata) THEN "
                    f"json_extract(source_metadata, '$.tags.{tag}') END"
                ),
            ),
        )
        op.create_index(f"game_source_{column}", "game_source", [column])
    op.execute("""
        CREATE TRIGGER chess_com_record_deletion BEFORE DELETE ON game
        BEGIN
            INSERT INTO chess_com_suppression (external_id, username, month, deleted_at)
            SELECT external_id, source_account,
                   coalesce(json_extract(source_metadata, '$.archive_month'),
                            strftime('%Y/%m', OLD.ended_at_ms / 1000, 'unixepoch')),
                   unixepoch()
            FROM game_source WHERE game_id = OLD.id AND provider = 'chess_com'
            ON CONFLICT (external_id) DO UPDATE SET
                username = excluded.username, month = excluded.month,
                deleted_at = excluded.deleted_at;
            DELETE FROM chess_com_review WHERE external_id IN (
                SELECT external_id FROM game_source
                WHERE game_id = OLD.id AND provider = 'chess_com'
            );
        END
    """)


def downgrade() -> None:
    for table in ("chess_com_account", "chess_com_review", "chess_com_suppression"):
        if op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Cannot downgrade while Chess.com synchronization records exist.")
    op.execute("DROP TRIGGER chess_com_record_deletion")
    for column in ("chess_com_pgn_site", "chess_com_pgn_link"):
        op.drop_index(f"game_source_{column}", table_name="game_source")
        op.drop_column("game_source", column)
    op.drop_index("game_source_url", table_name="game_source")
    for table in (
        "chess_com_suppression",
        "chess_com_review",
        "chess_com_archive",
        "chess_com_account",
    ):
        op.drop_table(table)
