"""Evaluate alternatives at the same root from the player's perspective."""

import io

import chess
import chess.engine
import chess.pgn

CP = 100
WDL = 0.10


def evaluation(info, colour):
    score = info["score"].pov(colour)
    wdl = info["wdl"].pov(colour) if "wdl" in info else None
    return {
        "cp": score.score(),
        "mate": score.mate(),
        "wdl": [wdl.wins, wdl.draws, wdl.losses] if wdl is not None else None,
        "expected": wdl.expectation() if wdl is not None else None,
        "pv": [move.uci() for move in info.get("pv", [])],
    }


def losses(best, played):
    values = []
    for field in ("cp", "expected"):
        a, b = best[field], played[field]
        values.append(max(0, a - b) if a is not None and b is not None else None)
    return values


def significant(cp, wdl, best, played):
    lost_mate = (best["mate"] or 0) > 0 and not (played["mate"] or 0) > 0
    return (wdl or 0) >= WDL or (cp or 0) >= CP or lost_mate


def phase(board):
    weights = {chess.QUEEN: 4, chess.ROOK: 2, chess.BISHOP: 1, chess.KNIGHT: 1}
    material = sum(
        weight * len(board.pieces(piece, colour))
        for piece, weight in weights.items()
        for colour in chess.COLORS
    )
    if material <= 8:
        return "endgame"
    home = sum(
        board.piece_type_at(square) in (chess.KNIGHT, chess.BISHOP)
        for square in (
            chess.B1,
            chess.G1,
            chess.C1,
            chess.F1,
            chess.B8,
            chess.G8,
            chess.C8,
            chess.F8,
        )
    )
    return "opening" if board.fullmove_number <= 15 and home >= 3 else "middlegame"


def analyse(engine, raw, username, depth, deep):
    game = chess.pgn.read_game(io.StringIO(raw))
    colour = game.headers["White"].casefold() == username.casefold()
    previous_clock = None
    initial = game.headers.get("TimeControl", "").partition("+")[0]
    if initial.isdecimal():
        previous_clock = float(initial)
    rows = []
    for node in game.mainline():
        board = node.parent.board()
        if board.turn != colour:
            continue
        move = node.move
        limit = chess.engine.Limit(depth=depth)
        info = engine.analyse(board, limit)
        best = evaluation(info, colour)
        played = (
            best
            if best["pv"][0] == move.uci()
            else evaluation(engine.analyse(board, limit, root_moves=[move]), colour)
        )
        cp, wdl = losses(best, played)
        actual_depth = depth
        if significant(cp, wdl, best, played):
            limit = chess.engine.Limit(depth=deep)
            best = evaluation(engine.analyse(board, limit), colour)
            played = (
                best
                if best["pv"][0] == move.uci()
                else evaluation(engine.analyse(board, limit, root_moves=[move]), colour)
            )
            cp, wdl = losses(best, played)
            actual_depth = deep
        flags = []
        if significant(cp, wdl, best, played):
            flags.append("major" if (wdl or 0) >= 0.25 or (cp or 0) >= 250 else "significant")
            candidate = chess.Move.from_uci(best["pv"][0])
            if board.is_capture(candidate) or board.gives_check(candidate) or candidate.promotion:
                flags.append("forcing_alternative")
        if best["expected"] is not None and played["expected"] is not None:
            if best["expected"] >= 0.9 and played["expected"] < 0.75:
                flags.append("lost_winning_advantage")
        rows.append(
            {
                "ply": board.ply() + 1,
                "fen": board.fen(),
                "phase": phase(board),
                "played": move.uci(),
                "best": best["pv"][0],
                "best_eval": best,
                "played_eval": played,
                "cp_loss": cp,
                "wdl_loss": wdl,
                "flags": flags,
                "depth": actual_depth,
                "clock_before": previous_clock,
                "clock_after": node.clock(),
            }
        )
        previous_clock = node.clock()
    return dict(game.headers), "white" if colour else "black", rows
