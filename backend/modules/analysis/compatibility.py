"""Comparability rules for analytical evidence."""

from collections.abc import Mapping
from typing import Any

import chess

LIMITS = ("requested_depth", "time_ms", "node_limit", "multipv")
CHANGES = ("cp_change", "expected_change", "cp_loss", "expected_loss")


def expected_lines(board: chess.Board, multipv: int, root_move: str | None) -> int:
    return 1 if root_move is not None else min(multipv, board.legal_moves.count())


def comparable(
    first: Mapping[Any, Any], second: Mapping[Any, Any], *, allow_terminal: bool = False
) -> bool:
    if first["eligibility"] != "eligible" or second["eligibility"] != "eligible":
        return False
    if first["terminal_outcome"] is not None or second["terminal_outcome"] is not None:
        return allow_terminal
    return (
        first["configuration"] == second["configuration"]
        and all(first[key] == second[key] for key in LIMITS)
        and (
            first["requested_depth"] is not None
            or first["attained_depth"] == second["attained_depth"]
        )
    )
