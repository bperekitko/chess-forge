"""Regression checks for the same eligibility gate used in all calibration modes."""

import unittest

import chess
import chess.engine

from tools.diagnostics.calibrate_holdout import loss, validate_line


def sample(board, depth=18):
    return dict(
        score=chess.engine.PovScore(chess.engine.Cp(30), board.turn),
        wdl=chess.engine.PovWdl(chess.engine.Wdl(300, 600, 100), board.turn),
        depth=depth,
        pv=[next(iter(board.legal_moves))],
    )


class HoldoutTests(unittest.TestCase):
    def test_exact_native_line_requires_depth_wdl_and_legal_forced_root(self):
        board = chess.Board()
        info = sample(board)
        self.assertTrue(validate_line(info, board, 18, None)["eligible"])
        self.assertFalse(validate_line(info, board, 19, None)["eligible"])
        self.assertFalse(validate_line(info, board, 18, chess.Move.from_uci("e2e4"))["eligible"])
        invalid = info | {"pv": [chess.Move.from_uci("e2e5")]}
        self.assertFalse(validate_line(invalid, board, 18, None)["eligible"])
        del info["wdl"]
        self.assertFalse(validate_line(info, board, 18, None)["eligible"])

    def test_black_root_reverses_bound_direction_in_white_storage(self):
        board = chess.Board("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1")
        info = sample(board) | {"lowerbound": True}
        line = validate_line(info, board, 18, None)
        self.assertEqual(line["bounds_white"], ["upperbound"])
        self.assertFalse(line["eligible"])
        self.assertEqual(line["cp"], -30)

    def test_mover_field_and_exact_terminal_mate(self):
        before = {"turn": "black", "ply": 0, "lines": [{"eligible": True, "expected": 0.3}]}
        after = {
            "turn": "white",
            "ply": 1,
            "lines": [],
            "terminal": {"kind": "CHECKMATE", "winner": "white", "mate_plies": 0},
        }
        self.assertAlmostEqual(loss(before, after), 0.7)
        after["terminal"]["winner"] = "black"
        self.assertEqual(loss(before, after), 0)
