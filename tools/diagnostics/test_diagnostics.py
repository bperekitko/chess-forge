"""Offline diagnostic regression tests."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path

import chess
import chess.engine

from .analysis import analyse, evaluation, phase
from .report import summarize
from .sources import local, select

PGN = """[White "Alice"]
[Black "Bob"]
[Date "2025.10.13"]
[Result "1-0"]
[TimeControl "600+5"]

1. e4 {[%clk 0:09:58]} e5 2. Bc4 {[%clk 0:09:55]} Nc6 1-0
"""


class StubEngine:
    def __init__(self):
        self.depths = []

    def analyse(self, board, limit, root_moves=None):
        self.depths.append(limit.depth)
        move = (
            root_moves[0]
            if root_moves
            else chess.Move.from_uci("d2d4" if board.fullmove_number == 1 else "g1f3")
        )
        score = 0 if root_moves else 200
        wdl = chess.engine.Wdl(100, 800, 100) if root_moves else chess.engine.Wdl(500, 450, 50)
        return {
            "score": chess.engine.PovScore(chess.engine.Cp(score), chess.WHITE),
            "wdl": chess.engine.PovWdl(wdl, chess.WHITE),
            "pv": [move],
        }


class DiagnosticTests(unittest.TestCase):
    def test_pgn_selection_keeps_clocks_and_deduplicates(self):
        missing = Counter()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.pgn"
            path.write_text(PGN + "\n" + PGN, encoding="utf-8")
            selected = list(select(local([path]), "ALICE", 100, missing))
        self.assertEqual(len(selected), 1)
        self.assertIn("[%clk 0:09:58]", selected[0][1])
        self.assertEqual(missing["duplicates"], 1)

    def test_analysis_rechecks_both_roots_and_uses_own_prior_clock(self):
        engine = StubEngine()
        item = analyse(engine, PGN, "alice", 18, 22)
        _, colour, rows = item
        self.assertEqual(colour, "white")
        self.assertEqual(engine.depths, [18, 18, 22, 22] * 2)
        self.assertEqual(rows[1]["clock_before"], 598)
        self.assertEqual(rows[0]["cp_loss"], 200)
        report, evidence = summarize([("game", item)], {}, Counter(), 1)
        self.assertEqual(report["analysed_games"], 1)
        self.assertEqual(report["results"]["colour"]["white"]["win"], 1)
        self.assertEqual(len(evidence), 2)
        self.assertEqual(evidence[0]["pgn"], "pgn/game.pgn")

    def test_mate_and_black_wdl_perspective(self):
        result = evaluation(
            {
                "score": chess.engine.PovScore(chess.engine.Mate(-2), chess.WHITE),
                "wdl": chess.engine.PovWdl(chess.engine.Wdl(0, 0, 1000), chess.WHITE),
            },
            chess.BLACK,
        )
        self.assertIsNone(result["cp"])
        self.assertEqual(result["mate"], 2)
        self.assertEqual(result["wdl"], [1000, 0, 0])
        self.assertEqual(phase(chess.Board("8/8/8/5k2/8/1K6/P7/8 w - - 0 1")), "endgame")
