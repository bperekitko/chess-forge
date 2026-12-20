from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import chess
import pytest
from test_analysis_data import position, spec
from test_analysis_queue import setup_database
from test_games import local_source
from test_phase_analytics import decision, game
from test_time_analytics import fixture_archive

from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.weakness.engine import observation_report, summarize, window_observations


def test_local_report_uses_canonical_game_and_compatible_run(tmp_path: Path) -> None:
    db = tmp_path / "observations.sqlite3"
    engine, queue, canonical = setup_database(db)
    store = queue.store
    store.games.add_source(canonical.id, local_source())
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE game SET result = ? WHERE id = ?", ("0-1", canonical.id.hex)
        )
    filters = PerformanceFilters()
    absent = observation_report(db, filters)
    source = absent["windows"]["current"]
    assert source["coverage"]["games"] == 1
    assert source["coverage"]["missing_compatible_run"] == 1
    assert source["coverage"]["source_decisions"] == 1
    assert source["metrics"]["opening_episode"]["unknown"] == 1

    run = store.create_run(spec(canonical))
    positions = []
    for index, (pv, wins) in enumerate((("e2e4", 800), ("e7e5", 700))):
        draft = position(index, pv)
        positions.append(
            draft.model_copy(
                update={
                    "search_protocol": "uci-newgame-standard-v1",
                    "lines": [
                        draft.lines[0].model_copy(
                            update={
                                "wins": wins,
                                "draws": 0,
                                "losses": 1000 - wins,
                                "attained_depth": 16,
                            }
                        )
                    ],
                }
            )
        )
    store.append(
        run.id,
        EvidenceBatch(
            positions=positions, lifecycle=Lifecycle(status="completed", completed_at_ms=200)
        ),
    )
    results = observation_report(db, filters)
    assert results == observation_report(db, filters)
    report = results["windows"]["current"]
    record = report["evidence"][canonical.id.hex]
    move = record["moves"][1]
    assert move["analysis"]["before"] == [1600, positions[0].id.hex]
    assert move["analysis"]["after"] == [1400, positions[1].id.hex]
    assert move["standard_loss_pp"] == 10
    assert move["viewer"] == f"/analysis/games/{canonical.id}?run={run.id}&ply=1"
    assert record["line_ranks"][positions[0].id.hex] == [1]
    assert report["metrics"]["opening"]["errors"] == 1
    assert report["metrics"]["opening"]["rate"] is None
    assert report["observations"]["conversion"][0]["later_crossings"] == [1]

    # A cohort-only snapshot cannot use engine results when profiles are ambiguous.
    # An explicit compatible profile restores the measured denominator.
    alternate = store.create_run(spec(canonical, engine_version="18"))
    store.append(
        alternate.id,
        EvidenceBatch(
            positions=[
                position(0, "e2e4"),
                position(1, "e7e5"),
            ],
            lifecycle=Lifecycle(status="completed", completed_at_ms=200),
        ),
    )
    cohort_id = results["cohort"]
    ambiguous = observation_report(db, PerformanceFilters(cohort=cohort_id))
    ambiguous_window = ambiguous["windows"]["current"]
    assert ambiguous_window["metrics"]["conversion"]["known"] == 0
    assert ambiguous_window["coverage"]["conversion_trigger_unknown"] == 1
    explicit = observation_report(
        db, PerformanceFilters(cohort=cohort_id, analysis_profile=results["analysis_profile"])
    )
    assert (
        explicit["windows"]["current"]["metrics"]["conversion"] == report["metrics"]["conversion"]
    )
    assert report["metrics"]["conversion"]["known"] == 1

    incompatible = observation_report(db, PerformanceFilters(analysis_profile="0" * 64))
    selected = incompatible["windows"]["current"]["evidence"][canonical.id.hex]
    assert selected["analysis_exclusion"] == "incompatible_completed_run"
    assert selected["moves"][1]["analysis"] is None
    assert selected["triggers"] == {"conversion": "unknown", "recovery": "unknown"}

    assert store.games.set_diagnostic_inclusion(canonical.id, included=False)
    excluded = observation_report(db, filters)
    assert excluded["selection_exclusions"] == {"diagnostic_exclusion": 1}
    assert not excluded["windows"]["current"]["evidence"]
    engine.dispose()


def replay_fixture(sans: list[str], moves: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
    board = chess.Board()
    source = [(ply, board.push_san(san).uci()) for ply, san in enumerate(sans, 1)]
    return game(
        "white",
        len(sans),
        moves,
        id=uuid4().hex,
        initial_fen=chess.STARTING_FEN,
        replay_fingerprint_valid=True,
        source_moves=source,
        result="0-1",
        provider_status=None,
        termination="resignation",
        analysis_exclusion=None,
        **fields,
    )


def test_deduplicates_move_evidence_with_secondary_labels_and_mate_witness() -> None:
    g = replay_fixture(
        ["f3", "e5", "g4", "Qh4#"],
        [decision(1, None), decision(3, 200, phase="endgame", before=[400, "before"])],
    )
    g["run"].update(id=UUID(int=1).hex, phases=["opening", "opening", "endgame"])
    report = window_observations([g, g], "standard")
    m = report["evidence"][g["id"]]["moves"][3]
    assert m["labels"] == {"allowed_mate_in_one": True, "endgame": True, "defensive": True}
    assert m["tactical_evidence"]["allowed_mate_in_one"][1]["g2g4"] == ["d8h4"]
    assert m["played_reply"] == "d8h4"
    assert report["coverage"]["source_decisions"] == 2
    for name in m["labels"]:
        assert report["metrics"][name]["errors"] == 1
    assert report["metrics"]["opening"]["unknown"] == 1
    assert report["metrics"]["opening_episode"]["unknown"] == 1

    no_engine = {**g, "run": None, "analysis_exclusion": "no_completed_run"}
    board_only = window_observations([no_engine], "standard")
    assert board_only["metrics"]["allowed_mate_in_one"]["errors"] == 1
    assert board_only["metrics"]["allowed_mate_in_one"]["severity_count"] == 0
    assert board_only["metrics"]["endgame"]["known"] == 0
    invalid = {**no_engine, "source_moves": [*g["source_moves"][:3], (4, "0000")]}
    assert (
        window_observations([invalid], "standard")["metrics"]["allowed_mate_in_one"]["known"] == 0
    )


def test_recovery_gap_preserves_crossing_mover_and_unknown_outcome() -> None:
    g = replay_fixture(
        ["e4", "e5", "Nf3"],
        [decision(1, None, before=[400, "anchor"]), decision(3, None, before=None)],
    )
    g["run"].update(id=UUID(int=1).hex, trace={0: [400, "anchor"], 2: [1000, "crossing"]})
    row = window_observations([g], "standard")["observations"]["recovery"][0]
    assert row["error"] is False
    assert row["gap"] and row["actor"] == "opponent"
    assert row["crossing_position"] == [1000, "crossing"]
    assert row["swing_pp"] is None
    g["run"]["trace"].pop(2)
    assert window_observations([g], "standard")["metrics"]["recovery"]["unknown"] == 1
    g["run"]["moves"][0]["before"] = None
    no_trigger = window_observations([g], "standard")
    assert no_trigger["coverage"]["recovery_trigger_unknown"] == 1
    assert no_trigger["metrics"]["recovery"]["unknown"] == 0


def test_reporting_floors_and_cost_with_missing_severity() -> None:
    items = [
        {"game": str(i // 5), "error": i == 0, "severity": 10 if i == 0 else None}
        for i in range(100)
    ]
    assert summarize(items[:-1], "decision")["supported"] is False
    report = summarize([*items, {"game": "unknown", "error": None, "severity": None}], "decision")
    assert report["known"] == 100
    assert report["unknown"] == 1
    assert report["cost"] == pytest.approx(0.1)
    assert report["rate_bounds"] == pytest.approx([1 / 101, 2 / 101])
    items[0]["severity"] = None
    assert summarize(items, "decision")["cost"] is None
    assert (
        summarize([{"game": str(i), "error": False, "severity": None} for i in range(20)], "game")[
            "cost"
        ]
        == 0
    )


def test_archived_debit_requires_compatible_quality_but_forfeit_is_source_fact(
    tmp_path: Path,
) -> None:
    db = tmp_path / "clock.sqlite3"
    gid = fixture_archive(db, "black", ending="timeout")
    report = observation_report(db, PerformanceFilters(time_control="600"))["windows"]["current"]
    evidence = report["evidence"][gid]
    assert evidence["clock_source"]["clock_provenance"] == "chess_com_primary_archive_pgn_clk"
    assert evidence["moves"][4]["clock"]["debit_ms"] == 1800
    assert evidence["moves"][4]["analysis"] is None
    assert report["coverage"]["clock_eligible_debits"] == 1
    assert report["coverage"]["clock_debit_with_loss"] == 0
    assert report["metrics"]["clock_intermediate"]["known"] == 0
    assert report["rapid_intermediate"]["adjusted"] is None
    assert report["observations"]["forfeit"][0]["forfeiting_side"] == "black"
    assert report["metrics"]["forfeit"]["errors"] == 1
