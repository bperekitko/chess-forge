"""Track committed changes to game analytics inputs by canonical game."""

import sqlalchemy as sa
from alembic import op

revision = "0022_analytics_revision"
down_revision = "0021_analysis_performance"
branch_labels = None
depends_on = None

GAME_FIELDS = (
    "profile_id",
    "primary_source_id",
    "variant",
    "initial_fen",
    "content_key",
    "included_in_diagnostics",
    "user_color",
    "played_on",
    "started_at_ms",
    "ended_at_ms",
    "rated",
    "time_class",
    "time_control",
    "initial_clock_ms",
    "increment_ms",
    "white_rating",
    "black_rating",
    "result",
    "termination",
)
RUN_FIELDS = (
    "game_id",
    "status",
    "completed_at_ms",
    "game_fingerprint",
    "engine_name",
    "engine_version",
    "engine_sha256",
    "methodology_version",
    "evaluation_version",
    "classification_version",
    "configuration",
    "search",
)
SOURCE_FIELDS = ("game_id", "provider", "external_id", "source_metadata")
INPUT_FIELDS = {
    "game_move": ("game_id", "ply", "uci"),
    "analysis_position": (
        "id",
        "run_id",
        "position_index",
        "fen",
        "history_identity",
        "configuration",
        "requested_depth",
        "time_ms",
        "node_limit",
        "multipv",
        "attained_depth",
        "purpose",
        "root_move",
        "terminal_outcome",
        "terminal_reason",
        "eligibility",
        "incomplete_reason",
        "search_protocol",
        "reuse_origin",
    ),
    "analysis_line": (
        "position_id",
        "rank",
        "pv",
        "cp",
        "attained_depth",
        "mate_winner",
        "wins",
        "draws",
        "losses",
        "bound",
    ),
    "analysis_move": (
        "run_id",
        "ply",
        "verification_id",
        "verification_reference_id",
        "preliminary_classification",
        "verified_classification",
        "verification_status",
    ),
    "analysis_critical": (
        "id",
        "run_id",
        "move_ply",
        "supersedes_id",
        "provenance",
        "verification_status",
    ),
}


def changed(fields: tuple[str, ...]) -> str:
    return " OR ".join(f"OLD.{field} IS NOT NEW.{field}" for field in fields)


def touch(game: str, *, deleted: bool = False) -> str:
    counter = (
        "UPDATE analytics_revision SET revision = revision + 1 "
        f"WHERE game_id = '' AND {game} IS NOT NULL;"
    )
    if deleted:
        return counter + f"DELETE FROM analytics_revision WHERE game_id = {game};"
    return (
        counter
        + f"""
        INSERT INTO analytics_revision (game_id, revision)
        SELECT {game}, revision FROM analytics_revision WHERE game_id = ''
        AND {game} IS NOT NULL AND EXISTS (SELECT 1 FROM game WHERE id = {game})
        ON CONFLICT(game_id) DO UPDATE SET revision = excluded.revision;
    """
    )


def trigger(
    table: str, action: str, body: str, *, when: str = "", fields: tuple[str, ...] = ()
) -> None:
    target = f" OF {', '.join(fields)}" if fields else ""
    predicate = f" WHEN {when}" if when else ""
    op.execute(f"""
        CREATE TRIGGER analytics_{table}_{action.lower()}
        AFTER {action}{target} ON {table}{predicate}
        BEGIN {body} END
    """)


def complete(row: str) -> str:
    return f"{row}.status = 'completed' AND {row}.completed_at_ms IS NOT NULL"


def input_game(table: str, row: str) -> str:
    if table == "game_move":
        return f"{row}.game_id"
    run_id = (
        f"(SELECT run_id FROM analysis_position WHERE id = {row}.position_id)"
        if table == "analysis_line"
        else f"{row}.run_id"
    )
    return f"(SELECT r.game_id FROM analysis_run r WHERE r.id = {run_id} AND {complete('r')})"


def upgrade() -> None:
    op.create_table(
        "analytics_revision",
        sa.Column("game_id", sa.String, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
    )
    op.execute("INSERT INTO analytics_revision (game_id, revision) VALUES ('', 0)")
    trigger("game", "INSERT", touch("NEW.id"))
    trigger("game", "DELETE", touch("OLD.id", deleted=True))
    trigger("game", "UPDATE", touch("NEW.id"), when=changed(GAME_FIELDS), fields=GAME_FIELDS)

    primary = "EXISTS (SELECT 1 FROM game WHERE primary_source_id = {row}.id)"
    trigger("game_source", "INSERT", touch("NEW.game_id"), when=primary.format(row="NEW"))
    trigger("game_source", "DELETE", touch("OLD.game_id"), when=primary.format(row="OLD"))
    trigger(
        "game_source",
        "UPDATE",
        touch("NEW.game_id"),
        when=f"({changed(SOURCE_FIELDS)}) AND {primary.format(row='NEW')}",
        fields=SOURCE_FIELDS,
    )

    trigger("analysis_run", "INSERT", touch("NEW.game_id"), when=complete("NEW"))
    trigger("analysis_run", "DELETE", touch("OLD.game_id"), when=complete("OLD"))
    trigger(
        "analysis_run",
        "UPDATE",
        touch("NEW.game_id") + touch("CASE WHEN OLD.game_id <> NEW.game_id THEN OLD.game_id END"),
        when=f"({changed(RUN_FIELDS)}) AND (({complete('OLD')}) OR ({complete('NEW')}))",
        fields=RUN_FIELDS,
    )

    for table, fields in INPUT_FIELDS.items():
        new, old = input_game(table, "NEW"), input_game(table, "OLD")
        trigger(table, "INSERT", touch(new), when=f"{new} IS NOT NULL")
        trigger(table, "DELETE", touch(old), when=f"{old} IS NOT NULL")
        trigger(
            table,
            "UPDATE",
            touch(f"coalesce({new}, {old})") + touch(f"CASE WHEN {old} <> {new} THEN {old} END"),
            when=f"({changed(fields)}) AND ({new} IS NOT NULL OR {old} IS NOT NULL)",
            fields=fields,
        )


def downgrade() -> None:
    for table in ("game", "game_source", "analysis_run", *INPUT_FIELDS):
        for action in ("insert", "update", "delete"):
            op.execute(f"DROP TRIGGER analytics_{table}_{action}")
    op.drop_table("analytics_revision")
