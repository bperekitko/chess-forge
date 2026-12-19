"""Canonical position identities for checking evidence overlap."""

import chess
from sqlalchemy import Connection


def position(fen: str) -> str:
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("A sample position must be a valid standard chess position.")
    return board.epd()


def game_positions(db: Connection, game_id: str, ply: int) -> set[str]:
    """Recover pre-move positions from legal canonical moves, including whole-game evidence."""
    fen = db.exec_driver_sql("SELECT initial_fen FROM game WHERE id=?", (game_id,)).scalar()
    if not fen:
        raise ValueError("Missing canonical game history.")
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("Invalid canonical game start.")
    positions = {}
    for expected, (stored, uci) in enumerate(
        db.exec_driver_sql(
            """SELECT ply, uci FROM game_move WHERE game_id=? AND (?=0 OR ply<=?) ORDER BY ply""",
            (game_id, ply, ply),
        ),
        1,
    ):
        if expected != stored:
            raise ValueError("Incomplete canonical game history.")
        positions[stored] = board.epd()
        move = board.parse_uci(uci)
        if not move:
            raise ValueError("Null moves cannot establish sample independence.")
        board.push(move)
    if not positions or (ply and ply not in positions):
        raise ValueError("Missing canonical decision.")
    return {positions[ply]} if ply else set(positions.values())
