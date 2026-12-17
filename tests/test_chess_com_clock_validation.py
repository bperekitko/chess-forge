import json
import sqlite3
from pathlib import Path

import chess
import pytest

from backend.modules.performance.archive_clock import (
    Clock,
    control_pair,
    debit,
    eligibility,
    ending,
    parse_clock,
)
from tools.diagnostics.chess_com_clock_validation import audit_game, make_snapshot, summarize


def test_pgn_clock_precision_and_invalid_annotations() -> None:
    assert parse_clock("[%emt 0:00:01.3]") == Clock(None, None, "missing")
    assert parse_clock("[%clk 0:09:58.7]") == Clock(598700, 1)
    assert parse_clock("[%clk 0:03:16]") == Clock(196000, 0)
    assert parse_clock("[%clk 1:02:03.015]") == Clock(3723015, 3)
    assert parse_clock("[%clk 0:00:61]") == Clock(None, None, "malformed")
    assert parse_clock("[%clk 0:00:06") == Clock(None, None, "malformed")
    assert parse_clock("[%clk 0:00:08] [%clk 0:00:07]") == Clock(None, None, "multiple")


def test_clock_debit_with_credit_precision_and_correction_flags() -> None:
    assert control_pair("600") == control_pair("600+0") == (600000, 0)
    assert control_pair("900+10") == (900000, 10000)
    assert control_pair("40/7200:3600") is None
    assert control_pair("0+5") is None
    assert debit(Clock(907900, 1), Clock(910600, 1), 10000) == (7300, 7200, 7400)
    assert debit(Clock(60000, 0), Clock(59800, 1), 0) == (200, -800, 1200)
    assert eligibility(Clock(60000, 0), Clock(59800, 1), 0) == "near_zero"
    assert eligibility(Clock(60000, 1), Clock(60100, 1), 0) == "negative_near_lexical_step"
    assert eligibility(Clock(60000, 1), Clock(60200, 1), 0) == "negative_beyond_lexical_step"
    assert eligibility(Clock(60000, 1), Clock(900, 1), 10000) == "below_earned_increment"
    assert eligibility(Clock(60000, 1), Clock(0, 1), 0) == "zero_clock_endpoint"
    assert eligibility(Clock(None, None, "missing"), Clock(59800, 1), 0) == "previous_missing"


def game_fixture(
    control: str = "60", *, terminates: str = "resigned", missing: bool = False
) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
    comment = "" if missing else "{[%clk 0:00:59.5]}"
    pgn = (
        f'[TimeControl "{control}"]\n[Result "1-0"]\n\n'
        f"1. e4 {comment} e5 {{[%clk 0:00:59.2]}} "
        "2. Nf3 {[%clk 0:00:58.3]} Nc6 {[%clk 0:00:57.4]} "
        "3. Bb5 {[%clk 0:00:57.7]} a6 {[%clk 0:00:56.2]} 1-0"
    )
    pair = control_pair(control)
    base, inc = pair if pair else (None, None)
    game: dict[str, object] = {
        "id": "game",
        "profile_id": "profile",
        "primary_source_id": "source",
        "result": "1-0",
        "initial_fen": chess.STARTING_FEN,
        "time_control": control,
        "initial_clock_ms": base,
        "increment_ms": inc or None,
        "included_in_diagnostics": True,
        "played_on": "2000-01-01",
        "user_color": "black",
    }
    source: dict[str, object] = {
        "id": "source",
        "original_pgn": pgn,
        "source_metadata": json.dumps(
            {
                "provider": {
                    "pgn": pgn,
                    "rules": "chess",
                    "time_class": "rapid",
                    "time_control": control,
                    "white": {"result": "win"},
                    "black": {"result": terminates},
                }
            }
        ),
    }
    moves: list[dict[str, object]] = [
        {"uci": uci, "clock_remaining_ms": ms, "elapsed_ms": None}
        for uci, ms in zip(
            ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"],
            [None if missing else 59500, 59200, 58300, 57400, 57700, 56200],
            strict=True,
        )
    ]
    return game, source, moves


def test_audit_same_player_endpoints_and_pgn_canonical_mismatch() -> None:
    game, source, moves = game_fixture()
    audited = audit_game(game, source, moves)
    records = audited["records"]
    assert records[0]["first_nominal_ms"] == 500
    assert records[1]["first_nominal_ms"] == 800
    assert records[2]["debit_ms"] == (1200, 1100, 1300)
    assert records[3]["debit_ms"] == (1800, 1700, 1900)
    assert records[-1]["flags"] == ["final_recorded_ply"]
    counts = summarize({"games": [audited, dict(audited, is_primary=False)], "snapshot_sha256": ""})
    assert counts["alignment"]["plies"] == 6
    assert counts["coverage"]["all"]["player/all"]["eligible"] == 1
    moves[0]["clock_remaining_ms"] = 59000
    records = audit_game(game, source, moves)["records"]
    assert "raw_canonical_disagreement" in records[2]["flags"]
    assert records[2]["debit_ms"] is None


def test_missing_clock_is_local_and_no_credit_assumption_for_unsupported_controls() -> None:
    audit = audit_game(*game_fixture(missing=True))
    assert audit["records"][0]["matches"]
    assert audit["records"][2]["flags"] == ["previous_missing"]
    assert audit["records"][4]["coverage"] == "eligible"
    audit = audit_game(*game_fixture("60+2"))
    assert audit["records"][3]["coverage"] == "increment_candidate"
    assert audit["records"][3]["debit_ms"] == (3800, 3700, 3900)
    assert audit["records"][-1]["coverage"] == "excluded"
    audit = audit_game(*game_fixture("40/7200:3600"))
    assert audit["game_issue"] == "unsupported_or_conflicting_control"


def test_timeout_abandonment_and_conflicting_result() -> None:
    assert ending({"white": "win", "black": "timeout"}, "1-0") == "timeout"
    assert ending({"white": "win", "black": "timeout"}, "0-1") == "unknown"
    assert ending({"white": "timevsinsufficient", "black": "timeout"}, "1/2-1/2") == (
        "timeout_draw"
    )
    audit = audit_game(*game_fixture(terminates="timeout"))
    assert "timeout_last_for_side" in audit["records"][-1]["flags"]
    assert audit["records"][-2]["flags"] == ["timeout_last_for_side"]
    assert audit["records"][3]["coverage"] == "eligible"
    audit = audit_game(*game_fixture(terminates="abandoned"))
    assert {r["coverage"] for r in audit["records"]} == {"excluded"}


def test_read_only_snapshot_disposable_database(tmp_path: Path) -> None:
    source, snapshot = tmp_path / "source.sqlite", tmp_path / "snapshot.sqlite"
    with sqlite3.connect(source) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE evidence (clock INTEGER)")
        db.execute("INSERT INTO evidence VALUES (1234)")
    make_snapshot(source, snapshot)
    with sqlite3.connect(snapshot) as db:
        assert db.execute("SELECT clock FROM evidence").fetchall() == [(1234,)]
    with pytest.raises(FileExistsError):
        make_snapshot(source, source)
