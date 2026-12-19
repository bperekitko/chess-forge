"""Exact immediate-mate rules shared with the historical validation."""

import chess


def mate_moves(board: chess.Board) -> list[chess.Move]:
    mates = []
    for move in list(board.legal_moves):
        board.push(move)
        if board.is_checkmate():
            mates.append(move)
        board.pop()
    return mates


def tactical_opportunities(board: chess.Board, played: chess.Move) -> dict[str, bool]:
    return {key: error for key, (error, _) in mating_evidence(board, played).items()}


def mating_evidence(
    board: chess.Board, played: chess.Move
) -> dict[str, tuple[bool, dict[str, list[str]]]]:
    if board.outcome(claim_draw=False) is not None:
        return {}
    immediate_mates = mate_moves(board)
    if immediate_mates:
        return {
            "missed_mate_in_one": (
                played not in immediate_mates,
                {"mating_moves": sorted(move.uci() for move in immediate_mates)},
            )
        }

    # Retain both permitting and preventing choices as exact board evidence.
    safe = []
    replies = {}
    for move in list(board.legal_moves):
        board.push(move)
        mates = mate_moves(board)
        if mates and not board.is_seventyfive_moves() and not board.is_fivefold_repetition():
            replies[move.uci()] = sorted(mate.uci() for mate in mates)
        else:
            safe.append(move.uci())
        board.pop()
    if replies and safe:
        return {
            "allowed_mate_in_one": (
                played.uci() in replies,
                {"safe_moves": sorted(safe), **dict(sorted(replies.items()))},
            )
        }
    return {}
