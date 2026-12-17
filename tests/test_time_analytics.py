import json
import sqlite3
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from test_analysis_queue import setup_database
from test_chess_com_clock_validation import game_fixture

from backend.modules.games.models import Color, Move
from backend.modules.games.store import GameStore
from backend.modules.performance.cache import PerformanceCache, ReportUnavailable
from backend.modules.performance.clock_observations import bands
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.performance.time_analytics import Cell, contrast_report


@pytest.mark.parametrize(
    ("start", "debit", "expected"),
    [
        ((29_800, 30_000), (500, 596), ("pressure", "rapid")),
        ((29_900, 30_100), (500, 598), ("ambiguous", "rapid")),
        ((30_000, 30_200), (500, 601), ("ambiguous", "ambiguous")),
        ((30_001, 30_100), (603, 6_000), ("normal", "intermediate")),
        ((30_001, 30_100), (6_020, 6_200), ("normal", "prolonged")),
        ((30_001, 30_100), (6_010, 6_200), ("normal", "ambiguous")),
        ((0, 100), (20, 40), ("pressure", "ambiguous")),
    ],
)
def test_lexical_screen_boundaries(
    start: tuple[int, int], debit: tuple[int, int], expected: tuple[str, str]
) -> None:
    assert bands(start, debit) == expected


def fixture_archive(
    db: Path,
    color: Color,
    *,
    ending: str = "resigned",
    missing: bool = False,
    provider_control: str = "600",
    canonical_control: str = "600",
) -> str:
    engine, _, base_game = setup_database(db)
    _, source, clocks = game_fixture("600", terminates=ending, missing=missing)
    pgn = str(source["original_pgn"])
    meta = json.loads(str(source["source_metadata"]))
    meta["provider"].update(rated=True, time_control=provider_control)
    moves = tuple(
        Move(
            ply=index,
            san=san,
            uci=str(clock["uci"]),
            clock_remaining_ms=ms if isinstance(ms := clock["clock_remaining_ms"], int) else None,
        )
        for index, (san, clock) in enumerate(
            zip(("e4", "e5", "Nf3", "Nc6", "Bb5", "a6"), clocks, strict=True), 1
        )
    )
    archive = base_game.model_copy(
        update={
            "id": uuid4(),
            "user_color": color,
            "rated": True,
            "time_class": "rapid",
            "time_control": canonical_control,
            "initial_clock_ms": 600_000,
            "result": "1-0",
            "moves": moves,
            "primary_source": base_game.primary_source.model_copy(
                update={
                    "id": uuid4(),
                    "external_id": "live:456",
                    "original_pgn": pgn,
                    "source_metadata": meta,
                }
            ),
        }
    )
    try:
        GameStore(engine).create(archive)
    finally:
        engine.dispose()
    return archive.id.hex


@pytest.mark.parametrize(
    ("color", "ending", "missing", "provider", "canonical", "eligible", "reason"),
    [
        ("white", "resigned", False, "600", "600", [3, 5], None),
        ("black", "resigned", False, "600+0", "600", [4], "final_recorded_ply"),
        ("white", "timeout", False, "600", "600", [3], "timeout_last_for_side"),
        ("black", "abandoned", False, "600", "600", [], "abandonment_game"),
        ("white", "resigned", True, "600", "600", [5], "previous_missing"),
        ("black", "resigned", False, "600+5", "600", [], "unsupported_or_conflicting_control"),
        ("black", "resigned", False, "600+1", "600+1", [], "outside_archive"),
    ],
)
def test_source_only_clock_coverage_and_manifest_evidence(
    tmp_path: Path,
    color: Color,
    ending: str,
    missing: bool,
    provider: str,
    canonical: str,
    eligible: list[int],
    reason: str | None,
) -> None:

    db = tmp_path / "source.db"
    game = UUID(
        fixture_archive(
            db,
            color,
            ending=ending,
            missing=missing,
            provider_control=provider,
            canonical_control=canonical,
        )
    )
    cache = PerformanceCache(db)
    filters = PerformanceFilters(time_control=canonical)
    try:
        body, status = cache.get_report(filters)
        report = json.loads(body)
        timing = report["current"]["time_analytics"]
        assert status == "miss"
        assert report["current"]["analyzed_games"] == 0
        assert timing["means"]["debit_seconds"]["value"] is None
        assert timing["means"]["debit_seconds"]["denominator"] == len(eligible)
        detail = cache.get_detail(game, manifest_id=report["manifest_id"])["evidence"]
        if reason == "outside_archive":
            assert detail["time_analytics"] is None
            assert timing["coverage"]["outside_archive_games"] == 1
            return
        assert timing["coverage"]["decisions"] == 3
        assert timing["coverage"]["debit_with_loss"] == 0
        records = detail["time_analytics"]["records"]
        assert [r["ply"] for r in records if r["debit_ms"] is not None] == eligible
        if reason:
            assert any(reason in r["exclusions"] for r in records)
        for record in records:
            if record["ply"] in eligible:
                assert record["previous_ply"] == record["ply"] - 2
                assert record["phase"] == "opening"
                assert record["current"]["raw_tags"][0].startswith("[%clk")
    finally:
        cache.close()


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        (
            "UPDATE game_move SET clock_remaining_ms = 58301 WHERE game_id=? AND ply=3",
            "raw_canonical_disagreement",
        ),
        (
            "UPDATE game_source SET original_pgn=original_pgn || ' ' WHERE game_id=?",
            "missing_or_conflicting_pgn",
        ),
    ],
)
def test_committed_clock_input_change_invalidates_evidence(
    tmp_path: Path, statement: str, reason: str
) -> None:

    db = tmp_path / "revision.db"
    game = UUID(fixture_archive(db, "white"))
    cache = PerformanceCache(db)
    filters = PerformanceFilters(time_control="600")
    try:
        body, _ = cache.get_report(filters)
        manifest = json.loads(body)["manifest_id"]
        with sqlite3.connect(db) as writer:
            writer.execute(statement, (game.hex,))
            assert cache.get_report(filters) == (body, "hit")
        with pytest.raises(ReportUnavailable):
            cache.get_detail(game, manifest_id=manifest)
        refreshed, status = cache.get_report(filters)
        timing = json.loads(refreshed)["current"]["time_analytics"]
        assert status == "miss"
        assert timing["exclusion_flags"][reason] > 0
    finally:
        cache.close()


def test_contrast_uses_common_strata_before_metric_floors_and_resamples_games() -> None:
    opening = ("opening", "interior", "")
    middle = ("middlegame", "interior", "")
    rows: list[dict[Cell, tuple[float, int]]] = [
        {(middle, 0): (100, 5), (middle, 1): (300, 5), (opening, 0): (0, 5)} for _ in range(20)
    ]
    first = contrast_report(rows, "loss", 20, 100, 9512, 2000)
    assert first["adjusted"] == -2
    assert first["unadjusted"] == -2.5
    assert first["dropped_strata"] == 1
    assert first["sides"]["rapid"]["common"]["denominator"] == 100
    assert first["uncertainty"]["adjusted"] == {
        "defined": 2000,
        "interval": [-2, -2],
        "degenerate": True,
    }
    rows[-1] = {(opening, 0): (0, 5)}
    sparse = contrast_report(rows, "loss", 20, 100, 9512, 2000)
    assert sparse["sides"]["rapid"]["all"]["supported"]
    assert not sparse["supported"]
    assert sparse["adjusted"] is None and sparse["unadjusted"] is None
