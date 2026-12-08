"""Store standard chess games, their complete main lines and source evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0010_game_foundation"
down_revision = "0009_bonus_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "game",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("profile_id", sa.Uuid(), sa.ForeignKey("user_profile.id"), nullable=False),
        sa.Column("primary_source_id", sa.Uuid(), nullable=False),
        sa.Column("variant", sa.Text(), nullable=False),
        sa.Column("user_color", sa.Text(), nullable=False),
        sa.Column("white_name", sa.Text()),
        sa.Column("black_name", sa.Text()),
        sa.Column("white_rating", sa.Integer()),
        sa.Column("black_rating", sa.Integer()),
        sa.Column("played_on", sa.Date()),
        sa.Column("started_at_ms", sa.Integer()),
        sa.Column("ended_at_ms", sa.Integer()),
        sa.Column("rated", sa.Boolean(create_constraint=True, name="game_rated")),
        sa.Column("time_class", sa.Text()),
        sa.Column("time_control", sa.Text()),
        sa.Column("initial_clock_ms", sa.Integer()),
        sa.Column("increment_ms", sa.Integer()),
        sa.Column("result", sa.Text()),
        sa.Column("termination", sa.Text()),
        sa.Column("opening", sa.Text()),
        sa.Column("eco", sa.Text()),
        sa.Column("initial_fen", sa.Text()),
        sa.Column("content_key", sa.Text()),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "included_in_diagnostics",
            sa.Boolean(create_constraint=True, name="game_diagnostics_flag"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["id", "primary_source_id"],
            ["game_source.game_id", "game_source.id"],
            name="game_primary_source",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.CheckConstraint("length(id) = 32 AND id NOT GLOB '*[^a-f0-9]*'", name="game_uuid"),
        sa.CheckConstraint("variant = 'standard'", name="game_standard_only"),
        sa.CheckConstraint("user_color IN ('white', 'black')", name="game_user_color"),
        sa.CheckConstraint("result IN ('1-0', '0-1', '1/2-1/2')", name="game_result"),
        sa.CheckConstraint("eco GLOB '[A-E][0-9][0-9]'", name="game_eco"),
        sa.CheckConstraint(
            "played_on >= '0001-01-01' AND date(played_on, '+0 days') IS played_on",
            name="game_calendar_date",
        ),
        sa.CheckConstraint("ended_at_ms >= started_at_ms", name="game_timestamp_order"),
        sa.CheckConstraint(
            "initial_fen IS NULL OR length(trim(initial_fen)) > 0", name="game_initial_fen"
        ),
        sa.CheckConstraint(
            "content_key IS NULL OR (initial_fen IS NOT NULL AND "
            "length(content_key) = 64 AND content_key NOT GLOB '*[^a-f0-9]*')",
            name="game_content_key",
        ),
        *(
            sa.CheckConstraint(
                f"typeof({field}) = 'integer' AND {field} >= 0 OR {field} IS NULL",
                name=f"game_{field}_nonnegative",
            )
            for field in ("white_rating", "black_rating", "initial_clock_ms", "increment_ms")
        ),
        *(
            sa.CheckConstraint(f"typeof({field}) IN ('integer', 'null')", name=f"game_{field}_type")
            for field in ("started_at_ms", "ended_at_ms")
        ),
    )
    op.create_index("game_profile_date", "game", ["profile_id", "played_on"])
    op.create_index("game_profile_content", "game", ["profile_id", "content_key"])

    op.create_table(
        "game_source",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "game_id", sa.Uuid(), sa.ForeignKey("game.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text()),
        sa.Column("source_url", sa.Text()),
        sa.Column("source_account", sa.Text()),
        sa.Column("pgn_filename", sa.Text()),
        sa.Column("pgn_game_number", sa.Integer()),
        sa.Column("original_pgn", sa.Text(), nullable=False),
        sa.Column("source_metadata", sa.JSON(none_as_null=True)),
        sa.Column("recorded_at_ms", sa.Integer(), nullable=False),
        sa.UniqueConstraint("game_id", "id", name="game_source_owner_key"),
        sa.UniqueConstraint("provider", "external_id", name="game_source_external_key"),
        sa.CheckConstraint(
            "length(id) = 32 AND id NOT GLOB '*[^a-f0-9]*'", name="game_source_uuid"
        ),
        sa.CheckConstraint(
            "provider IN ('chess_com', 'lichess', 'pgn')", name="game_source_provider"
        ),
        sa.CheckConstraint(
            "provider = 'pgn' OR external_id IS NOT NULL", name="game_source_online_id"
        ),
        sa.CheckConstraint(
            "external_id IS NULL OR (length(external_id) > 0 AND trim(external_id) = external_id)",
            name="game_source_id_text",
        ),
        sa.CheckConstraint(
            "(provider = 'pgn' AND source_account IS NULL) OR "
            "(provider != 'pgn' AND pgn_filename IS NULL AND pgn_game_number IS NULL)",
            name="game_source_provenance_fields",
        ),
        sa.CheckConstraint(
            "pgn_game_number IS NULL OR "
            "(typeof(pgn_game_number) = 'integer' AND pgn_game_number > 0)",
            name="game_source_pgn_game_number",
        ),
        sa.CheckConstraint(
            "length(trim(original_pgn, char(9, 10, 13, 32))) > 0", name="game_source_original"
        ),
        sa.CheckConstraint(
            "CASE WHEN json_valid(source_metadata) THEN json_type(source_metadata) = 'object' "
            "ELSE source_metadata IS NULL END",
            name="game_source_metadata",
        ),
        sa.CheckConstraint(
            "typeof(recorded_at_ms) = 'integer' AND recorded_at_ms >= 0",
            name="game_source_recorded_at",
        ),
    )
    op.create_table(
        "game_move",
        sa.Column(
            "game_id", sa.Uuid(), sa.ForeignKey("game.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("ply", sa.Integer(), primary_key=True),
        sa.Column("previous_ply", sa.Integer(), sa.Computed("nullif(ply - 1, 0)")),
        sa.Column("san", sa.Text(), nullable=False),
        sa.Column("uci", sa.Text(), nullable=False),
        sa.Column("fen_after", sa.Text()),
        sa.Column("clock_remaining_ms", sa.Integer()),
        sa.Column("elapsed_ms", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["game_id", "previous_ply"],
            ["game_move.game_id", "game_move.ply"],
            name="game_move_previous_ply",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.CheckConstraint("typeof(ply) = 'integer' AND ply > 0", name="game_move_positive_ply"),
        sa.CheckConstraint("length(trim(san)) > 0", name="game_move_san"),
        sa.CheckConstraint(
            "(uci GLOB '[a-h][1-8][a-h][1-8]' OR "
            "uci GLOB '[a-h][27][a-h][18][qrbn]') AND substr(uci, 1, 2) != substr(uci, 3, 2)",
            name="game_move_uci",
        ),
        sa.CheckConstraint(
            "fen_after IS NULL OR length(trim(fen_after)) > 0", name="game_move_fen"
        ),
        *(
            sa.CheckConstraint(
                f"{field} IS NULL OR (typeof({field}) = 'integer' AND {field} >= 0)",
                name=f"game_move_{field}_nonnegative",
            )
            for field in ("clock_remaining_ms", "elapsed_ms")
        ),
    )
    op.create_index("game_move_predecessor", "game_move", ["game_id", "previous_ply"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM game)")):
        raise RuntimeError("Cannot downgrade while saved games exist.")
    op.drop_table("game_move")
    op.drop_table("game_source")
    op.drop_table("game")
