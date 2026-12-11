"""Add explicit verification pairs and preserve unsupported legacy claims."""

import json
from typing import Any

import chess
from alembic import op

from backend.modules.analysis.compatibility import CHANGES, comparable, expected_lines

revision = "0016_analysis_verification"
down_revision = "0015_analysis_data"
branch_labels = None
depends_on = None

LEGACY_REASON = "Legacy verification lacks comparable evidence under revision 0016."


def upgrade() -> None:
    connection = op.get_bind()
    for table in ("analysis_move", "analysis_critical"):
        connection.exec_driver_sql(
            f"ALTER TABLE {table} ADD COLUMN verification_reference_id CHAR(32) "
            "REFERENCES analysis_position(id) ON DELETE CASCADE"
        )
        connection.exec_driver_sql(
            f"ALTER TABLE {table} ADD COLUMN legacy_claims JSON "
            "CHECK (legacy_claims IS NULL OR "
            "(json_valid(legacy_claims) AND json_type(legacy_claims) = 'object'))"
        )

    positions = {}
    query = """
        SELECT p.*, (SELECT json_group_array(json_extract(pv, '$[0]'))
                     FROM analysis_line WHERE position_id=p.id) AS roots
        FROM analysis_position p
    """
    for row in connection.exec_driver_sql(query).mappings():
        position = dict(row)
        position["configuration"] = json.loads(position["configuration"])
        positions[position["id"]] = position
        if position["eligibility"] != "eligible" or position["terminal_outcome"] is not None:
            continue
        board = chess.Board(position["fen"])
        expected = expected_lines(board, position["multipv"], position["root_move"])
        roots = json.loads(position["roots"])
        if expected and all(isinstance(uci, str) for uci in roots):
            if len(roots) == len({board.parse_uci(uci) for uci in roots}) == expected:
                continue
        connection.exec_driver_sql(
            "UPDATE analysis_position SET eligibility='incomplete', incomplete_reason=? WHERE id=?",
            ("Legacy eligible claim lacked complete distinct MultiPV evidence.", position["id"]),
        )
        position["eligibility"] = "incomplete"

    for move in connection.exec_driver_sql("SELECT * FROM analysis_move").mappings():
        claims: dict[str, Any] = {}
        if move["verification_status"] == "verified":
            for key in ("verification_status", "verified_classification", "unresolved_reason"):
                claims[key] = move[key]
            connection.exec_driver_sql(
                "UPDATE analysis_move SET verification_status='unresolved', "
                "verified_classification=NULL, unresolved_reason=? WHERE run_id=? AND ply=?",
                (LEGACY_REASON, move["run_id"], move["ply"]),
            )
        if any(move[key] is not None for key in CHANGES) and not comparable(
            positions[move["before_id"]], positions[move["after_id"]], allow_terminal=True
        ):
            claims.update({key: move[key] for key in CHANGES})
            connection.exec_driver_sql(
                "UPDATE analysis_move SET cp_change=NULL, expected_change=NULL, "
                "cp_loss=NULL, expected_loss=NULL WHERE run_id=? AND ply=?",
                (move["run_id"], move["ply"]),
            )
        if claims:
            connection.exec_driver_sql(
                "UPDATE analysis_move SET legacy_claims=? WHERE run_id=? AND ply=?",
                (json.dumps(claims), move["run_id"], move["ply"]),
            )

    candidates = connection.exec_driver_sql("""
        SELECT c.*, gm.uci AS played_move FROM analysis_critical c
        JOIN analysis_run r ON r.id=c.run_id
        LEFT JOIN game_move gm ON gm.game_id=r.game_id AND gm.ply=c.move_ply
    """).mappings()
    for candidate in candidates:
        verification = positions.get(candidate["verification_id"])
        wrong_root = verification is not None and (
            verification["root_move"] != candidate["played_move"]
        )
        resolved = candidate["verification_status"] in {"verified", "rejected"}
        demote = resolved and (
            candidate["move_ply"] is not None
            or wrong_root
            or verification is None
            or verification["eligibility"] != "eligible"
        )
        claims = {}
        if demote:
            claims.update({key: candidate[key] for key in ("verification_status", "reason")})
            connection.exec_driver_sql(
                "UPDATE analysis_critical SET verification_status='unresolved', "
                "reason=? WHERE id=?",
                (LEGACY_REASON, candidate["id"]),
            )
        if wrong_root:
            claims["verification_id"] = candidate["verification_id"]
            connection.exec_driver_sql(
                "UPDATE analysis_critical SET verification_id=NULL WHERE id=?", (candidate["id"],)
            )
        if claims:
            connection.exec_driver_sql(
                "UPDATE analysis_critical SET legacy_claims=? WHERE id=?",
                (json.dumps(claims), candidate["id"]),
            )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.exec_driver_sql("SELECT 1 FROM analysis_run LIMIT 1").first():
        raise RuntimeError("Cannot downgrade while analysis evidence exists.")
    for table in ("analysis_move", "analysis_critical"):
        connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN legacy_claims")
        connection.exec_driver_sql(f"ALTER TABLE {table} DROP COLUMN verification_reference_id")
