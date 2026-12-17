"""Hand-calculated disposable cases for the performance validation protocol."""

import json
from collections import Counter

import chess
import pytest

from tools.diagnostics.performance_evidence import group_material, white_expectations
from tools.diagnostics.performance_metrics import (
    band_difference,
    bootstrap,
    clock_bands,
    concentration,
    first_opening,
    opportunities,
    reconstructed_interval,
    recovery,
    select_run,
    source_score,
    split_days,
    trigger,
    verification,
)


def test_exact_wdl_checkmate_and_automatic_draw() -> None:
    board = chess.Board()
    position = {
        "eligibility": "eligible",
        "fen": board.fen(en_passant="fen"),
        "terminal_outcome": None,
        "multipv": 1,
        "root_move": None,
        "attained_depth": 18,
        "requested_depth": 18,
    }
    line = dict(
        rank=1,
        bound=None,
        attained_depth=18,
        pv=json.dumps(["e2e4"]),
        cp=50,
        mate_winner=None,
        wins=600,
        draws=200,
        losses=200,
    )
    (white,) = white_expectations(position, [line], board)
    assert (white, 2000 - white) == (1400, 600)
    assert white_expectations(position, [dict(line, bound="lower")], board) == []
    assert white_expectations(position, [dict(line, pv='["e2e5"]')], board) == []
    assert white_expectations(position, [], board) == []
    for move in ("f3", "e5", "g4", "Qh4#"):
        board.push_san(move)
    mate = dict(
        position,
        fen=board.fen(en_passant="fen"),
        terminal_outcome="black",
        terminal_reason="checkmate",
    )
    assert white_expectations(mate, [], board, terminal=True) == [0]
    assert white_expectations(dict(mate, terminal_outcome="white"), [], board, terminal=True) == []
    draw = chess.Board("8/8/8/8/8/8/2k5/K7 w - - 0 1")
    assert white_expectations(
        dict(
            mate,
            fen=draw.fen(en_passant="fen"),
            terminal_outcome="draw",
            terminal_reason="insufficient_material",
        ),
        [],
        draw,
        terminal=True,
    ) == [1000]


def test_reanalysis_and_date_split_preserve_canonical_units() -> None:
    recent = {"id": "b", "finished": 2, "moves": [{"loss": None}]}
    older = {"id": "a", "finished": 1, "moves": [{"loss": 0}]}
    assert select_run([recent, older]) is recent
    assert select_run([recent, older], coverage=True) is older
    games = [
        {"id": str(i), "date": day}
        for i, day in enumerate(["2026-01-02", "2026-01-01", "2026-01-03", "2026-01-03", None])
    ]
    dev, hold, cutoff = split_days(games)
    assert [g["id"] for g in dev] == ["1", "0"]
    assert [g["id"] for g in hold] == ["2", "3"]
    assert cutoff == "2026-01-03"


def test_trigger_coverage_thresholds_and_recovery_attribution() -> None:
    moves = [
        {"ply": 1, "before": [1300, "0"], "loss": 200, "phase": "opening"},
        {"ply": 3, "before": [1700, "2"], "loss": None, "phase": "opening"},
        {"ply": 5, "before": [1800, "4"], "loss": 199, "phase": "middlegame"},
    ]
    assert first_opening(moves) == ("event", 1)
    assert first_opening(moves[1:]) == ("unknown", None)
    assert trigger(moves, lambda b: b >= 1600) == ("triggered", 3)
    assert trigger([dict(moves[0], before=None), *moves[1:]], lambda b: b >= 1600) == (
        "unknown",
        None,
    )
    result = opportunities([("one", m) for m in moves], 0.65, 0.1)
    assert (result["misses"], result["known"], result["unknown"]) == (1, 2, 1)
    assert result["rate"] == 0.5
    assert result["bounds"] == [1 / 3, 2 / 3]
    assert result["opportunity_games"] == 1
    trace = {1: [200, "b"], 2: [500, "c"], 4: [1100, "e"]}
    assert recovery(trace, 1, 4, {1, 3}) == ("recovered", 4, "opponent", True, None)
    assert recovery(trace, 1, 3, {1, 3}) == ("unknown", None, None, True, None)
    assert recovery(trace, 1, 2, {1}) == ("no", None, None, False, None)
    assert source_score({"provider_status": "aborted", "color": "white", "result": "1-0"}) is None


def test_concentration_and_material_groups() -> None:
    losses = Counter({100: 1, 50: 1, 0: 18})
    assert concentration(losses, 1) == concentration(losses, 5) == 2 / 3
    assert concentration(losses, 10) == 1
    assert concentration(Counter({0: 20}), 10) is None
    bishop = ((0, 1, 1, 0, 2), (0, 1, 0, 0, 0))
    knight = ((0, 1, 0, 1, 1), (0, 1, 0, 0, 0))
    assert bishop != knight
    assert group_material(bishop) == group_material(knight)


def test_clock_reconstruction_and_sensitivity() -> None:
    assert reconstructed_interval(60_000, 58_000, 2_000, 0) == (4000, 4000)
    assert reconstructed_interval(5_000, 33_000, 30_000, 0) == (2000, 2000)
    assert reconstructed_interval(33_000, 32_000, 0, 0) == (1000, 1000)
    assert reconstructed_interval(10_000, 10_005, 0, 10) == (0, 5)
    assert reconstructed_interval(10_000, 10_011, 0, 10) is None
    assert clock_bands(None, None, 60_000, 0, (0.05, 3), (0.02, 0.2)) == (None, None)
    assert clock_bands((2995, 3005), (59, 61), 60_000, 0, (0.05, 3), (0.02, 0.2)) == (None, None)
    decision = (4000, 4000), (100, 100), 60_000, 0
    assert clock_bands(*decision, (0.05, 3), (0.02, 0.2)) == ("normal", "intermediate")
    assert clock_bands(*decision, (0.1, 3), (0.04, 0.2)) == ("pressure", "rapid")
    decision = (7000, 7000), (1600, 1600), 60_000, 2000
    assert clock_bands(*decision, (0.05, 3), (0.02, 0.2)) == ("normal", "intermediate")
    assert clock_bands(*decision, (0.05, 5), (0.02, 0.15)) == ("pressure", "prolonged")


def test_common_support_and_dropped_strata() -> None:
    def move(phase: str, loss: int) -> dict[str, object]:
        return {"phase": phase, "before": [1000, "p"], "loss": loss}

    result = band_difference(
        {
            "pressure": [("a", move("opening", 200)), ("b", move("endgame", 600))],
            "normal": [("c", move("opening", 100))],
        },
        "pressure",
        "normal",
        lambda m: m["loss"] / 2000,
    )
    assert result["unadjusted"] == pytest.approx(0.15)
    assert result["adjusted"] == pytest.approx(0.05)
    assert result["common_games"] == [1, 1]
    assert result["dropped_strata"] == 1


def test_paired_verification_keeps_pending_and_unresolved_out_of_verified() -> None:
    base = {
        "ply": 1,
        "loss": 200,
        "label": "mistake",
        "phase": "opening",
        "color": "white",
        "before": [1500, "before"],
        "verified_label": "blunder",
        "deeper": None,
        "alternatives": None,
        "same_root": [1500, 1301, "ref", "forced", "white", None],
        "flags": [("flag", "missed_opportunity", "verified")],
    }
    strata, paired, _ = verification(
        [
            ("a", dict(base, status="verified")),
            ("b", dict(base, status="unresolved")),
            ("c", dict(base, status="pending", same_root=None, flags=[])),
        ]
    )
    assert strata["major"]["selected"] == 2
    assert strata["major"]["eligible_pair_linked"] == 2
    assert strata["major"]["resolved"] == 1
    assert paired["major->major"] == 1
    assert paired["verified_misses"] == 1
    assert paired["wdl_verified_misses"] == 0


def test_cutoff_and_bootstrap_distinguish_zero_loss_from_missing_evidence() -> None:
    base = {
        "date": "2026-01-01",
        "start": None,
        "end": None,
        "color": "white",
        "provider_status": None,
        "result": "1-0",
        "standard": True,
        "plies": 2,
    }
    move = {"ply": 1, "loss": 0, "label": "best", "before": [1000, "before"], "phase": "opening"}
    run = {"moves": [move], "trace": {}, "finished": 1, "id": "run"}
    result = bootstrap(
        [dict(base, id="a", profiles={"profile": [run]})],
        "profile",
        {
            "bootstrap_seed": 9512,
            "bootstrap_replicates": 2000,
            "concentration": [1, 5, 10],
            "opportunity_base": [0.65, 0.1],
        },
    )
    assert result["metrics"]["loss"] == {
        "defined": 2000,
        "interval": [0, 0],
        "degenerate": True,
    }
    assert result["metrics"]["top10"] == {
        "defined": 0,
        "interval": None,
        "degenerate": False,
    }
