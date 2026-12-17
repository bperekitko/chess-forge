import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from test_analysis_queue import setup_database

from backend.modules.performance import cache as cache_module
from backend.modules.performance import report
from backend.modules.performance.cache import PerformanceCache, ReportUnavailable
from backend.modules.performance.corpus import PerformanceFilters, read_corpus
from backend.modules.performance.statistics import termination, time_forfeit


def test_cache_is_read_only_and_invalidates_commits_filters_method_and_restore(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = tmp_path / "cache.sqlite3"
    engine, _, game = setup_database(db)
    cache = PerformanceCache(db, max_entries=2)
    filters = PerformanceFilters()
    builds = 0

    def counted(database: Path, applied: PerformanceFilters, **kwargs: Any) -> dict[str, Any]:
        nonlocal builds
        builds += 1
        return read_corpus(database, applied, **kwargs)

    monkeypatch.setattr(cache_module, "read_corpus", counted)
    try:
        body, status = cache.get_report(filters)
        assert status == "miss"
        manifest = json.loads(body)["manifest_id"]
        assert cache.get_report(filters) == (body, "hit")
        detail = cache.get_detail(game.id, manifest_id=manifest)
        assert detail["game_id"] == game.id.hex and detail["evidence"]["moves"] == []
        assert builds == 1

        # An uncommitted value never becomes the report's revision.
        with sqlite3.connect(db) as writer:
            writer.execute("UPDATE game SET included_in_diagnostics=0 WHERE id=?", (game.id.hex,))
            assert cache.get_report(filters) == (body, "hit")
            writer.commit()
        with pytest.raises(ReportUnavailable):
            cache.get_detail(game.id, manifest_id=manifest)
        after, status = cache.get_report(filters)
        assert status == "miss" and json.loads(after)["status"] == "empty"

        assert cache.get_report(PerformanceFilters(provider="pgn"))[1] == "miss"
        assert cache.get_report(PerformanceFilters(provider="lichess"))[1] == "miss"
        assert cache.get_report(filters)[1] == "miss"
        monkeypatch.setattr(report, "VERSION", "method-fixture")
        after_method, status = cache.get_report(filters)
        assert status == "miss" and json.loads(after_method)["version"] == "method-fixture"
        cache.reset()
        assert cache.get_report(filters)[1] == "miss"
    finally:
        cache.close()
        engine.dispose()


def test_write_during_calculation_cannot_publish_stale_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = tmp_path / "during.sqlite3"
    engine, _, game = setup_database(db)
    cache = PerformanceCache(db)
    original = report.performance_report

    def change_after_snapshot(
        corpus: dict[str, Any], filters: PerformanceFilters
    ) -> dict[str, Any]:
        data = original(corpus, filters)
        with sqlite3.connect(db) as writer:
            writer.execute("UPDATE game SET included_in_diagnostics=0 WHERE id=?", (game.id.hex,))
        return data

    monkeypatch.setattr(report, "performance_report", change_after_snapshot)
    try:
        body, status = cache.get_report(PerformanceFilters())
        assert status == "uncached"
        with pytest.raises(ReportUnavailable):
            cache.get_detail(game.id, manifest_id=json.loads(body)["manifest_id"])
        monkeypatch.setattr(report, "performance_report", original)
        fresh, status = cache.get_report(PerformanceFilters())
        assert status == "miss" and json.loads(fresh)["status"] == "empty"
    finally:
        cache.close()
        engine.dispose()


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            {"provider": "chess_com", "provider_results": {"white": "timeout", "black": "win"}},
            (True, "white"),
        ),
        (
            {"provider": "chess_com", "provider_results": {"white": "win", "black": "timeout"}},
            (None, None),
        ),
        (
            {"provider": "chess_com", "provider_results": {"white": "timeout", "black": "timeout"}},
            (None, None),
        ),
        (
            {"provider": "lichess", "provider_status": "outoftime", "provider_winner": "black"},
            (True, "white"),
        ),
        (
            {"provider": "lichess", "provider_status": "outoftime", "provider_winner": "white"},
            (None, None),
        ),
        ({"provider": "lichess", "provider_status": "outoftime"}, (None, None)),
        ({"provider": "pgn"}, (None, None)),
        (
            {"provider": "lichess", "provider_status": "outoftime", "result": "1/2-1/2"},
            (False, None),
        ),
        (
            {
                "provider": "chess_com",
                "result": "1/2-1/2",
                "provider_results": {"white": "timevsinsufficient", "black": "insufficient"},
            },
            (False, None),
        ),
    ],
)
def test_timeout_attribution_requires_agreement_with_source(
    source: dict[str, object],
    expected: tuple[bool | None, str | None],
) -> None:
    game = {
        "result": "0-1",
        "color": "white",
        "termination": "Time forfeit",
        "provider_status": None,
        **source,
    }
    assert time_forfeit(game, termination(game)) == expected
