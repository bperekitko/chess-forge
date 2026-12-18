"""Hand-calculated fixtures for the 09.6.2 offline experiment."""

import chess
import pytest

from tools.diagnostics.weakness_validation import (
    metrics,
    overlap,
    selection_bounds,
    shadow_bands,
    tactical_opportunities,
)


def test_tactical_opportunities_include_safe_moves_and_mate() -> None:
    board = chess.Board()
    board.push_san("f3")
    board.push_san("e5")
    assert tactical_opportunities(board, board.parse_san("g4")) == {"allowed_mate_in_one": True}
    assert tactical_opportunities(board, board.parse_san("e4")) == {"allowed_mate_in_one": False}
    board.push_san("g4")
    fen = board.fen()
    assert tactical_opportunities(board, board.parse_san("Qh4#")) == {"missed_mate_in_one": False}
    assert tactical_opportunities(board, board.parse_san("Nc6")) == {"missed_mate_in_one": True}
    assert board.fen() == fen
    board.push_san("Qh4#")
    assert tactical_opportunities(board, chess.Move.null()) == {}


def test_cost_uses_known_outcomes_and_the_same_error_set() -> None:
    rows = [
        {"game": "a", "error": False, "severity": None},
        {"game": "a", "error": True, "severity": 10},
        {"game": "b", "error": True, "severity": 40},
        {"game": "c", "error": None, "severity": None},
    ]
    result = metrics(rows)
    assert (result["known"], result["unknown"], result["success"], result["errors"]) == (3, 1, 1, 2)
    assert (result["games"], result["error_games"]) == (2, 2)
    assert result["severity"] == 25
    assert result["cost"] == pytest.approx((2 / 3) * 25)
    assert result["rate_bounds"] == [0.5, 0.75]
    assert result["game_weighted_rate"] == 0.75
    assert metrics(rows[:1])["cost"] == 0
    assert metrics(rows[3:])["cost"] is None
    assert metrics([*rows, {"game": "b", "error": True, "severity": None}])["cost"] is None


def test_overlap_uses_game_and_ply_and_keeps_episode_links_unresolved() -> None:
    event = {"game": "a", "ply": 5, "error": True}
    other = {"game": "b", "ply": 5, "error": True}
    items = {
        "mate": [event],
        "opening": [event, other],
        "endgame": [],
        "defensive": [other],
        "conversion": [{"game": "a", "ply": 1, "later_crossings": [5]}],
    }
    result = overlap(items)
    assert result["unique"] == 2
    assert result["labels"] == 4
    assert result["primary"]["phase_first"] == {"mate": 1, "opening": 1}
    assert result["primary"]["defense_first"] == {"mate": 1, "defensive": 1}
    assert result["conversion_crossings_also_labelled"] == 1
    assert items["opening"] == [event, other]


def test_shadow_gates_require_recurrence_and_do_not_break_cutoff_ties() -> None:
    supported = {
        "games": 20,
        "known": 100,
        "unknown": 0,
        "error_games": 6,
        "severity": 25,
        "rate": 0.3,
    }
    baseline = dict.fromkeys(("opening", "endgame", "defensive", "conversion", "mate"), supported)
    baseline["mate"] = dict(supported, error_games=1)
    baseline["defensive"] = dict(supported, unknown=6)
    assert shadow_bands(baseline, (20, 100), 5, (10, 30, 20), 0.95) == {
        "opening": "high",
        "endgame": "high",
        "defensive": "insufficient",
        "conversion": "high",
        "mate": "low",
    }
    tied = selection_bounds({"a": "high", "b": "medium", "c": "medium", "d": "medium"})
    assert tied["guaranteed"] == ["a"]
    assert tied["possible"] == ["a", "b", "c", "d"]
