"""Add append-only game analysis evidence and versioned provenance."""

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0015_analysis_data"
down_revision = "0014_engine_resources"
branch_labels = None
depends_on = None

TABLES = (
    "analysis_critical",
    "analysis_move",
    "analysis_line",
    "analysis_position",
    "analysis_run",
)


def uuid(name: str, *, primary: bool = False, optional: bool = False) -> sa.Column[UUID]:
    return sa.Column(name, sa.Uuid(), primary_key=primary, nullable=optional)


def text(name: str, *, optional: bool = False) -> sa.Column[str]:
    return sa.Column(name, sa.Text(), nullable=optional)


def integer(name: str, *, optional: bool = False) -> sa.Column[int]:
    return sa.Column(name, sa.Integer(), nullable=optional)


def digest(name: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"length({name}) = 64 AND {name} NOT GLOB '*[^a-f0-9]*'")


def nonnegative(*names: str) -> list[sa.CheckConstraint]:
    return [
        sa.CheckConstraint(f"{name} IS NULL OR (typeof({name}) = 'integer' AND {name} >= 0)")
        for name in names
    ]


def object_data(name: str) -> sa.Column[dict[str, Any]]:
    return sa.Column(name, sa.JSON(), nullable=False)


def json_type(name: str, kind: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"json_valid({name}) AND json_type({name}) = '{kind}'")


def evidence(name: str, index: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["run_id", name, index],
        ["analysis_position.run_id", "analysis_position.id", "analysis_position.position_index"],
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "analysis_run",
        uuid("id", primary=True),
        uuid("game_id"),
        text("game_fingerprint"),
        text("engine_name"),
        text("engine_version"),
        text("engine_sha256"),
        object_data("configuration"),
        object_data("search"),
        text("methodology_version"),
        text("evaluation_version"),
        text("classification_version"),
        text("status"),
        integer("created_at_ms"),
        integer("started_at_ms", optional=True),
        integer("completed_at_ms", optional=True),
        text("failure", optional=True),
        text("incomplete_reason", optional=True),
        sa.ForeignKeyConstraint(["game_id"], ["game.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("id", "game_id"),
        digest("game_fingerprint"),
        digest("engine_sha256"),
        json_type("configuration", "object"),
        json_type("search", "object"),
        *nonnegative("created_at_ms", "started_at_ms", "completed_at_ms"),
        sa.CheckConstraint("started_at_ms IS NULL OR started_at_ms >= created_at_ms"),
        sa.CheckConstraint(
            "completed_at_ms IS NULL OR completed_at_ms >= coalesce(started_at_ms, created_at_ms)"
        ),
        sa.CheckConstraint(
            "(status = 'incomplete' AND completed_at_ms IS NULL) OR "
            "(status IN ('completed','failed','cancelled') AND completed_at_ms IS NOT NULL)"
        ),
        sa.CheckConstraint("(status = 'failed') = (failure IS NOT NULL)"),
        sa.CheckConstraint("status != 'completed' OR incomplete_reason IS NULL"),
    )
    op.create_index(
        "ix_analysis_run_game_created", "analysis_run", ["game_id", "created_at_ms", "id"]
    )
    op.create_table(
        "analysis_position",
        uuid("id", primary=True),
        uuid("run_id"),
        integer("position_index"),
        text("fen"),
        text("history_identity"),
        text("search_identity"),
        object_data("configuration"),
        integer("requested_depth", optional=True),
        integer("time_ms", optional=True),
        integer("node_limit", optional=True),
        integer("multipv"),
        integer("attained_depth", optional=True),
        integer("duration_ms", optional=True),
        integer("nodes", optional=True),
        integer("nps", optional=True),
        text("purpose"),
        text("root_move", optional=True),
        text("terminal_outcome", optional=True),
        text("terminal_reason", optional=True),
        text("eligibility"),
        text("incomplete_reason", optional=True),
        sa.ForeignKeyConstraint(["run_id"], ["analysis_run.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("run_id", "id", "position_index"),
        digest("history_identity"),
        digest("search_identity"),
        json_type("configuration", "object"),
        *nonnegative("position_index", "attained_depth", "duration_ms", "nodes", "nps"),
        sa.CheckConstraint("typeof(multipv) = 'integer' AND multipv BETWEEN 1 AND 256"),
        *(
            sa.CheckConstraint(f"{k} IS NULL OR (typeof({k}) = 'integer' AND {k} > 0)")
            for k in ("requested_depth", "time_ms", "node_limit")
        ),
        sa.CheckConstraint(
            "terminal_outcome IS NOT NULL OR "
            "coalesce(requested_depth, time_ms, node_limit) IS NOT NULL"
        ),
        sa.CheckConstraint(
            "(terminal_outcome IS NULL AND terminal_reason IS NULL) OR "
            "(terminal_outcome IS NOT NULL AND terminal_outcome IN ('white','black','draw') AND "
            "terminal_reason IS NOT NULL AND root_move IS NULL AND "
            "coalesce(attained_depth,duration_ms,nodes,nps) IS NULL AND eligibility = 'eligible')"
        ),
        sa.CheckConstraint(
            "(eligibility = 'eligible' AND incomplete_reason IS NULL) OR "
            "(eligibility IN ('ineligible','incomplete') AND incomplete_reason IS NOT NULL)"
        ),
    )
    op.create_index("ix_analysis_position_search", "analysis_position", ["search_identity"])
    op.create_index(
        "ix_analysis_position_run_index", "analysis_position", ["run_id", "position_index"]
    )
    op.create_table(
        "analysis_line",
        sa.Column(
            "position_id",
            sa.Uuid(),
            sa.ForeignKey("analysis_position.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("rank", sa.Integer(), primary_key=True),
        sa.Column("pv", sa.JSON(), nullable=False),
        integer("cp", optional=True),
        integer("mate", optional=True),
        integer("attained_depth", optional=True),
        *nonnegative("attained_depth"),
        text("mate_winner", optional=True),
        integer("wins", optional=True),
        integer("draws", optional=True),
        integer("losses", optional=True),
        text("bound", optional=True),
        sa.CheckConstraint("typeof(rank) = 'integer' AND rank BETWEEN 1 AND 256"),
        json_type("pv", "array"),
        sa.CheckConstraint(
            "typeof(cp) IN ('integer','null') AND typeof(mate) IN ('integer','null')"
        ),
        sa.CheckConstraint("cp IS NULL OR mate IS NULL"),
        sa.CheckConstraint(
            "(mate IS NULL AND mate_winner IS NULL) OR "
            "(mate > 0 AND mate_winner IS 'white') OR (mate < 0 AND mate_winner IS 'black')"
        ),
        sa.CheckConstraint(
            "(wins IS NULL AND draws IS NULL AND losses IS NULL) OR "
            "(typeof(wins) = 'integer' AND typeof(draws) = 'integer' AND "
            "typeof(losses) = 'integer' AND min(wins, draws, losses) >= 0 AND "
            "wins + draws + losses = 1000)"
        ),
        sa.CheckConstraint(
            "bound IS NULL OR (bound IN ('lower','upper') AND coalesce(cp,mate) IS NOT NULL)"
        ),
    )
    op.create_table(
        "analysis_move",
        uuid("run_id", primary=True),
        sa.Column("ply", sa.Integer(), primary_key=True),
        uuid("game_id"),
        text("mover"),
        uuid("before_id"),
        uuid("after_id"),
        uuid("verification_id", optional=True),
        sa.Column("before_index", sa.Integer(), sa.Computed("ply - 1")),
        integer("cp_change", optional=True),
        sa.Column("expected_change", sa.Float()),
        integer("cp_loss", optional=True),
        sa.Column("expected_loss", sa.Float()),
        text("preliminary_classification", optional=True),
        text("verified_classification", optional=True),
        text("position_state", optional=True),
        text("phase", optional=True),
        integer("clock_before_ms", optional=True),
        integer("clock_after_ms", optional=True),
        integer("thinking_ms", optional=True),
        text("clock_validity"),
        text("clock_provenance", optional=True),
        text("classification_version"),
        text("verification_status"),
        text("unresolved_reason", optional=True),
        sa.ForeignKeyConstraint(
            ["run_id", "game_id"], ["analysis_run.id", "analysis_run.game_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["game_id", "ply"], ["game_move.game_id", "game_move.ply"], ondelete="CASCADE"
        ),
        evidence("before_id", "before_index"),
        evidence("after_id", "ply"),
        evidence("verification_id", "before_index"),
        *nonnegative("cp_loss", "clock_before_ms", "clock_after_ms", "thinking_ms"),
        sa.CheckConstraint("expected_change BETWEEN -1 AND 1"),
        sa.CheckConstraint("expected_loss BETWEEN 0 AND 1"),
        sa.CheckConstraint("mover IN ('white','black')"),
        sa.CheckConstraint("clock_validity IN ('valid','unavailable','unreliable')"),
        sa.CheckConstraint(
            "thinking_ms IS NULL OR (clock_validity = 'valid' AND clock_provenance IS NOT NULL)"
        ),
        sa.CheckConstraint("verification_status IN ('pending','verified','unresolved')"),
        sa.CheckConstraint("verified_classification IS NULL OR verification_status = 'verified'"),
        sa.CheckConstraint(
            "(verification_status = 'unresolved') = (unresolved_reason IS NOT NULL)"
        ),
        sa.CheckConstraint("verification_status != 'verified' OR verification_id IS NOT NULL"),
    )
    op.create_index("ix_analysis_move_source", "analysis_move", ["game_id", "ply"])
    op.create_table(
        "analysis_critical",
        uuid("id", primary=True),
        uuid("run_id"),
        integer("position_index"),
        uuid("position_id"),
        integer("move_ply", optional=True),
        text("flag"),
        text("flag_version"),
        text("provenance"),
        text("severity", optional=True),
        uuid("verification_id", optional=True),
        text("verification_status"),
        uuid("supersedes_id", optional=True),
        sa.UniqueConstraint("run_id", "id", "position_index"),
        sa.ForeignKeyConstraint(
            ["run_id", "supersedes_id", "position_index"],
            [
                "analysis_critical.run_id",
                "analysis_critical.id",
                "analysis_critical.position_index",
            ],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("supersedes_id IS NULL OR supersedes_id != id"),
        text("reason", optional=True),
        evidence("position_id", "position_index"),
        evidence("verification_id", "position_index"),
        sa.ForeignKeyConstraint(
            ["run_id", "move_ply"],
            ["analysis_move.run_id", "analysis_move.ply"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("move_ply IS NULL OR move_ply = position_index + 1"),
        sa.CheckConstraint("verification_status IN ('pending','verified','rejected','unresolved')"),
        sa.CheckConstraint(
            "(verification_status IN ('rejected','unresolved')) = (reason IS NOT NULL)"
        ),
        sa.CheckConstraint(
            "verification_status NOT IN ('verified','rejected') OR verification_id IS NOT NULL"
        ),
    )
    op.create_index(
        "ix_analysis_critical_run_index", "analysis_critical", ["run_id", "position_index"]
    )


def downgrade() -> None:
    for table in TABLES:
        if op.get_bind().exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError("Cannot downgrade while analysis evidence exists.")
    for table in TABLES:
        op.drop_table(table)
