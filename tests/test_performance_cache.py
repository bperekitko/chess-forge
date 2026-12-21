import json
import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from test_analysis_data import position
from test_analysis_queue import request, setup_database
from test_games import local_source

from backend.modules.analysis.models import EvidenceBatch
from backend.modules.analysis.queue import Step
from backend.modules.performance import cache as cache_module
from backend.modules.performance import report
from backend.modules.performance.cache import PerformanceCache, ReportUnavailable
from backend.modules.performance.corpus import PerformanceFilters, read_corpus, read_game_evidence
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


def test_coaching_cache_is_separate_and_invalidates_with_game_changes(tmp_path: Path) -> None:
    db = tmp_path / "coaching.sqlite3"
    engine, _, game = setup_database(db)
    cache = PerformanceCache(db)
    filters = PerformanceFilters(dashboard=True)
    try:
        regular, _ = cache.get_report(filters)
        compact, status = cache.get_report(filters, coaching=True)
        assert status == "miss"
        assert cache.get_report(filters, coaching=True) == (compact, "hit")
        assert cache.get_report(filters) == (regular, "hit")
        assert "manifest_id" not in json.loads(compact)
        assert json.loads(regular)["manifest_id"]
        with sqlite3.connect(db) as writer:
            writer.execute("UPDATE game SET included_in_diagnostics=0 WHERE id=?", (game.id.hex,))
        refreshed, status = cache.get_report(filters, coaching=True)
        assert status == "miss" and json.loads(refreshed)["status"] == "empty"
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
        corpus: dict[str, Any], filters: PerformanceFilters, *, coaching: bool = False
    ) -> dict[str, Any]:
        data = original(corpus, filters, coaching=coaching)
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


def test_queue_checkpoint_telemetry_and_eta_do_not_invalidate_report(tmp_path: Path) -> None:
    db = tmp_path / "progress.sqlite3"
    engine, queue, game = setup_database(db)
    cache = PerformanceCache(db)
    filters = PerformanceFilters()
    try:
        body, status = cache.get_report(filters)
        assert status == "miss"
        manifest = json.loads(body)["manifest_id"]
        (job,) = queue.enqueue([request(game)])
        lease = uuid4()
        assert queue.claim(lease) is not None
        assert queue.publish(
            job.run.id,
            lease,
            Step(checkpoint=1, evidence=EvidenceBatch(positions=[position(0, "e2e4")])),
        )
        with sqlite3.connect(db) as writer:
            writer.execute(
                """UPDATE analysis_job SET updated_at_ms=updated_at_ms+1,
                   ready_at_ms=coalesce(ready_at_ms,0)+1, performance='{}' WHERE run_id=?""",
                (job.run.id.hex,),
            )
        assert queue.get(job.run.id).status == "queued"
        assert cache.get_report(filters) == (body, "hit")
        assert cache.get_detail(game.id, manifest_id=manifest)["manifest_id"] == manifest
        assert queue.claim(lease) is not None
        assert queue.publish(job.run.id, lease, Step(checkpoint=2, completed=True))
        assert cache.get_report(filters)[1] == "miss"
        with pytest.raises(ReportUnavailable):
            cache.get_detail(game.id, manifest_id=manifest)
    finally:
        cache.close()
        engine.dispose()


def test_import_exclusion_and_deletion_only_invalidate_matching_scopes(tmp_path: Path) -> None:
    db = tmp_path / "scopes.sqlite3"
    engine, queue, game = setup_database(db)
    cache = PerformanceCache(db)
    white = PerformanceFilters(color="white")
    black = PerformanceFilters(color="black")
    try:
        white_body, _ = cache.get_report(white)
        assert json.loads(white_body)["current"]["population"] == 1
        assert json.loads(cache.get_report(black)[0])["status"] == "empty"
        imported = game.model_copy(
            update={
                "id": uuid4(),
                "user_color": "black",
                "primary_source": local_source().model_copy(update={"pgn_game_number": 12}),
            }
        )
        queue.store.games.create(imported)
        black_body, status = cache.get_report(black)
        assert status == "miss"
        assert json.loads(black_body)["current"]["population"] == 1
        assert cache.get_report(white) == (white_body, "hit")
        dashboard = PerformanceFilters(dashboard=True, provider="chess_com")
        all_games = PerformanceFilters(dashboard=True)
        scoped_body, _ = cache.get_report(dashboard)
        mixed = json.loads(cache.get_report(all_games)[0])
        assert mixed["source_results"]["current"]["population"] == 2
        assert cache.get_detail(imported.id, manifest_id=mixed["manifest_id"])["run_id"] is None
        with sqlite3.connect(db) as writer:
            writer.execute(
                "UPDATE game SET included_in_diagnostics=0 WHERE id=?", (imported.id.hex,)
            )
        assert cache.get_report(black)[1] == "miss"
        assert cache.get_report(white) == (white_body, "hit")
        assert cache.get_report(dashboard) == (scoped_body, "hit")
        with pytest.raises(ReportUnavailable):
            cache.get_detail(imported.id, manifest_id=mixed["manifest_id"])
        refreshed, status = cache.get_report(all_games)
        assert status == "miss"
        assert json.loads(refreshed)["source_results"]["current"]["population"] == 1
        assert queue.store.delete_game(imported.id)
        assert cache.get_report(black)[1] == "miss"
        assert cache.get_report(white) == (white_body, "hit")
        with sqlite3.connect(db) as reader:
            assert (
                reader.execute(
                    "SELECT 1 FROM analytics_revision WHERE game_id=?", (imported.id.hex,)
                ).fetchone()
                is None
            )
    finally:
        cache.close()
        engine.dispose()


def test_queue_write_during_cold_build_can_publish_matching_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = tmp_path / "cold.sqlite3"
    engine, queue, game = setup_database(db)
    cache = PerformanceCache(db)
    (job,) = queue.enqueue([request(game)])
    original = report.performance_report

    def write_telemetry(
        corpus: dict[str, Any], filters: PerformanceFilters, *, coaching: bool = False
    ) -> dict[str, Any]:
        with sqlite3.connect(db) as writer:
            writer.execute(
                "UPDATE analysis_job SET updated_at_ms=updated_at_ms+1 WHERE run_id=?",
                (job.run.id.hex,),
            )
        return original(corpus, filters, coaching=coaching)

    monkeypatch.setattr(report, "performance_report", write_telemetry)
    try:
        body, status = cache.get_report(PerformanceFilters())
        assert status == "miss"
        assert cache.get_report(PerformanceFilters()) == (body, "hit")
        manifest = json.loads(body)["manifest_id"]
        assert cache.get_detail(game.id, manifest_id=manifest)["game_id"] == game.id.hex
    finally:
        cache.close()
        engine.dispose()


def test_evidence_read_rejects_a_scope_changed_during_the_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = tmp_path / "evidence-race.sqlite3"
    engine, _, game = setup_database(db)
    cache = PerformanceCache(db)

    def exclude_after_read(
        database: Path, game_id: str, run_id: str | None, depth: int | None
    ) -> dict[str, Any] | None:
        evidence = read_game_evidence(database, game_id, run_id, depth)
        with sqlite3.connect(database) as writer:
            writer.execute("UPDATE game SET included_in_diagnostics=0 WHERE id=?", (game_id,))
        return evidence

    try:
        body, _ = cache.get_report(PerformanceFilters())
        manifest = json.loads(body)["manifest_id"]
        monkeypatch.setattr(cache_module, "read_game_evidence", exclude_after_read)
        with pytest.raises(ReportUnavailable):
            cache.get_detail(game.id, manifest_id=manifest)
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
