from typing import Any

import chess
import pytest

from backend.modules.analysis.standard import phase
from backend.modules.performance.corpus import identifier
from backend.modules.performance.evidence import material
from backend.modules.performance.phases import (
    collect_opening,
    collect_quality,
    opening_evidence,
    position_state,
)
from backend.modules.performance.phases import (
    window_report as phase_window_report,
)
from backend.modules.performance.report import (
    GAME_FLOOR,
    MOVE_FLOOR,
    GameSample,
    bootstrap,
    metric_value,
)


def decision(ply: int, loss: int | None, **fields: Any) -> dict[str, Any]:
    return {
        "ply": ply,
        "loss": loss,
        "before": [1000, f"before-{ply}"],
        "after": [1000 - loss, f"after-{ply}"] if loss is not None else None,
        "phase": "opening",
        "material": None,
        "label": None,
        "status": None,
        "same_root": None,
        "verified_label": None,
        "flags": [],
        **fields,
    }


def game(color: str, plies: int, moves: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
    return {
        "color": color,
        "date": None,
        "start": None,
        "end": None,
        "id": color,
        "start_type": "standard",
        "plies": plies,
        "run": {
            "plies": plies,
            "trace": {},
            "moves": moves,
            "phases": ["opening"] * (plies + 1),
        },
        **fields,
    }


@pytest.mark.parametrize(("color", "first", "second"), [("white", 1, 3), ("black", 2, 4)])
def test_first_opening_error_requires_prefix_and_resolved_same_root(
    color: str, first: int, second: int
) -> None:
    opponent = "white" if color == "black" else "black"
    earlier = decision(first, None)
    candidate = decision(
        second,
        200,
        same_root=[1000, 0, "reference", "played", None, opponent],
        status="unresolved",
        verified_label="blunder",
    )
    source = game(color, second + 2, [earlier, candidate, decision(second + 2, None)])
    assert opening_evidence(source)["first_error"]["reason"] == "missing_standard_pair"
    earlier["loss"] = 0
    event = opening_evidence(source)["first_error"]
    assert (event["status"], event["ply"], event["full_move"]) == ("event", second, 2)
    assert event["before"][1] == f"before-{second}"
    assert (event["confirmed_major"], event["confirmed_forced_loss"]) == (False, False)
    candidate["status"] = "verified"
    event = opening_evidence(source)["first_error"]
    assert (event["confirmed_major"], event["confirmed_forced_loss"]) == (True, True)
    assert event["same_root"][2:4] == ["reference", "played"]


def test_initial_segment_stops_even_when_opening_returns_before_players_next_move() -> None:
    board = chess.Board()
    phases = [phase(board)]
    for uci in ("g1f3", "g8f6", "b1c3", "b8c6", "c3b1", "c6b8"):
        board.push_uci(uci)
        phases.append(phase(board))
    assert phases == ["opening"] * 3 + ["middlegame"] * 2 + ["middlegame", "opening"]
    source = game(
        "black", 8, [decision(2, 0), decision(4, None), decision(6, None), decision(8, 201)]
    )
    source["run"]["phases"] = [*phases, "opening", "opening"]
    assert opening_evidence(source)["first_error"] == {
        "status": "no_event",
        "reason": None,
        "segment_end": 3,
    }
    assert opening_evidence(game("black", 1, []))["first_error"]["reason"] == "no_opening_decisions"
    assert phase(chess.Board(), has_promotion=True) == "middlegame"


def test_checkpoints_hold_individual_and_paired_player_expectations() -> None:
    samples = []
    for index in range(24):
        source = game("white" if index % 2 else "black", 30, [])
        source["run"]["trace"] = {20: [0, "zero"], 30: [2000, "terminal"]}
        source["run"]["phases"][20] = "middlegame"
        source["run"]["phases"][30] = "endgame"
        sample = GameSample(source)
        sample.opening = opening_evidence(source)
        collect_opening(sample.opening, sample.add)
        samples.append(sample)
    for source in (game("black", 19, [], run=None), game("white", 30, [], run=None)):
        sample = GameSample(source)
        sample.opening = opening_evidence(source)
        samples.append(sample)
    setup = game("white", 31, [], start_type="setup")
    assert opening_evidence(setup)["checkpoints"]["15"]["status"] == "excluded_start"
    report = phase_window_report(samples, bootstrap, metric_value, GAME_FLOOR, MOVE_FLOOR)
    checkpoint = report["opening_snapshots"]["10"]
    assert checkpoint["value"] == 0
    assert checkpoint["coverage"] == {"eligible": 24, "ended_early": 1, "missing_evidence": 1}
    pair = report["paired_snapshot_change"]
    assert (pair["denominator"], pair["value"], pair["no_observed_variation"]) == (24, 100, True)
    assert pair["uncertainty"]["interval"] == [100, 100]
    assert samples[0].opening["checkpoints"]["15"]["observation"] == [2000, "terminal"]


def test_quality_uses_before_phase_and_separate_label_and_group_floors() -> None:
    board = chess.Board("4k3/p7/8/8/8/8/P4B2/4K3 b - - 0 1")
    assert phase(board) == "endgame"
    exact = material(board, chess.BLACK)
    assert exact == ((0, 0, 0, 0, 1), (0, 0, 1, 0, 1))
    other = ((0, 0, 0, 0, 2), (0, 0, 0, 1, 1))
    tier = {"protocol": "verified"}
    samples = []
    for index in range(20):
        sample = GameSample({"date": None, "start": None, "end": None, "id": str(index)})
        moves = [
            decision(
                ply,
                100,
                phase="endgame",
                material=exact if index < 19 else other,
                label="mistake" if ply == 1 else None,
                before=[1600, f"b-{ply}"],
                status="verified",
                same_root=[1600, 1500, "ref", "forced", None, None],
                verified_label="best",
                verification_tier=tier,
            )
            for ply in range(1, 6)
        ]
        moves.append(decision(6, None, phase="middlegame", before=None))
        sample.phase_coverage = collect_quality(moves, len(moves), sample.add)
        samples.append(sample)
    report = phase_window_report(samples, bootstrap, metric_value, GAME_FLOOR, MOVE_FLOOR)
    endgame = report["phases"]["endgame"]
    assert endgame["loss"]["value"] == 5
    assert endgame["position_states"]["advantaged"]["loss"]["denominator"] == 100
    assert endgame["preliminary_major"]["denominator"] == 20
    assert endgame["preliminary_major"]["value"] is None
    verified = endgame["verified_major_by_tier"][identifier(tier)]
    assert (verified["denominator"], verified["value"]) == (100, 0)
    assert len(report["endgame_material"]["exact"]) == 2
    assert all(not row["loss"]["supported"] for row in report["endgame_material"]["exact"])
    (grouped,) = report["endgame_material"]["grouped"]
    assert grouped["loss"]["value"] == 5
    compact = phase_window_report(
        samples, None, metric_value, GAME_FLOOR, MOVE_FLOOR, coaching=True
    )
    assert set(compact["endgame_material"]) == {"grouped"}
    assert compact["endgame_material"]["grouped"][0]["loss"]["value"] == 5
    insufficient = phase_window_report(
        samples[:-1], None, metric_value, GAME_FLOOR, MOVE_FLOOR, coaching=True
    )
    assert insufficient["endgame_material"] == {"grouped": []}
    unknown = report["phases"]["middlegame"]["position_states"]["unknown"]
    assert unknown["coverage"]["missing_before"] == 20
    assert unknown["loss"]["denominator"] == 0
    assert [position_state([e, "id"]) for e in (400, 401, 1599, 1600)] == [
        "disadvantaged",
        "interior",
        "interior",
        "advantaged",
    ]


def test_first_error_median_resamples_whole_games_and_uses_even_midpoint() -> None:
    samples = []
    for index in range(24):
        ply = 7 if index < 12 else 9
        source = game("white", ply, [decision(ply, 200)], id=str(index))
        sample = GameSample(source)
        sample.opening = opening_evidence(source)
        collect_opening(sample.opening, sample.add)
        samples.append(sample)
    report = phase_window_report(samples, bootstrap, metric_value, GAME_FLOOR, MOVE_FLOOR)
    timing = report["first_opening_error"]["median_full_move"]
    assert (timing["value"], timing["denominator"], timing["numerator"]) == (4.5, 24, None)
    assert timing["uncertainty"]["interval"] == [4.0, 5.0]
