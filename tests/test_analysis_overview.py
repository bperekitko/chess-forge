from pathlib import Path
from uuid import uuid4

from test_analysis_data import move, position, spec
from test_analysis_queue import request, setup_database
from test_games import local_source

from backend.modules.analysis.library import LibraryFilters, read_library
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.analysis.overview import read_corpus


def test_corpus_counts_distinct_games_and_preserves_best_historical_coverage(
    tmp_path: Path,
) -> None:
    engine, queue, game = setup_database(tmp_path / "overview.db")
    store = queue.store
    assert read_corpus(store).without_analysis == 1
    imported = game.model_copy(
        update={"id": uuid4(), "primary_source": local_source(), "included_in_diagnostics": False}
    )
    store.games.create(imported)
    source = local_source().model_copy(update={"pgn_game_number": 3})
    store.games.add_source(game.id, source)

    for created in (100, 220):
        complete = store.create_run(spec(game).model_copy(update={"created_at_ms": created}))
        first, second, third = position(0, "e2e4"), position(1, "e7e5"), position(2, "g1f3")
        result = store.append(
            complete.id,
            EvidenceBatch(
                positions=[first, second, third],
                moves=[move(1, first, second, black=False), move(2, second, third, black=True)],
                lifecycle=Lifecycle(status="completed", completed_at_ms=created + 50),
            ),
        )
        assert result.coverage.comparable
    newer = store.create_run(spec(game).model_copy(update={"created_at_ms": 300}))
    store.append(
        newer.id,
        EvidenceBatch(
            positions=[position(0, "e2e4")],
            lifecycle=Lifecycle(status="failed", failure="Interrupted", completed_at_ms=350),
        ),
    )

    partial = store.create_run(spec(imported))
    # Finished processing with observations at all indexes, but no eligible adjacent pairs.
    result = store.append(
        partial.id,
        EvidenceBatch(
            positions=[position(0, "e2e4"), position(1, "e7e5"), position(2, "g1f3")],
            lifecycle=Lifecycle(status="completed", completed_at_ms=200),
        ),
    )
    assert not result.coverage.comparable
    corpus = read_corpus(store)
    assert (corpus.total, corpus.eligible, corpus.partial, corpus.without_analysis) == (2, 1, 1, 0)
    assert corpus.providers == {"chess_com": 1, "pgn": 2, "lichess": 0}
    assert corpus.excluded == 1
    assert {row.id: row.coverage for row in corpus.recent} == {
        game.id: "eligible",
        imported.id: "partial",
    }
    for coverage in ("eligible", "partial"):
        rows = read_library(store, LibraryFilters(coverage=coverage)).games
        assert len(rows) == 1
        assert rows[0].id == (game.id if coverage == "eligible" else imported.id)
        assert rows[0].active_job is None
    engine.dispose()


def test_job_page_identity_and_active_cursor_filter(tmp_path: Path) -> None:
    engine, queue, game = setup_database(tmp_path / "jobs.db")
    first = queue.enqueue([request(game)])[0]
    queue.change(first.run.id, "cancel", None)
    second = queue.change(first.run.id, "reanalyze", None)
    assert [job.sequence for job in queue.list_jobs(0, 1)] == [first.sequence]
    [active] = queue.list_jobs(0, 1, active_only=True)
    assert active.run.id == second.run.id
    assert active.game.white_name == game.white_name
    assert active.game.played_on == "2026-12-01"
    assert not queue.list_jobs(active.sequence, 1, active_only=True)
    assert read_corpus(queue.store).recent[0].has_job
    assert read_corpus(queue.store).without_analysis == 1
    engine.dispose()
