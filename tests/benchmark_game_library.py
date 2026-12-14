"""Measure library and Overview reads on a controlled local corpus.

Run with PYTHONPATH=.:tests .venv/bin/python tests/benchmark_game_library.py.
"""

from datetime import date
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from uuid import uuid4

import chess
from benchmark_analysis_queue import measure
from test_analysis_data import move, position, spec
from test_analysis_queue import setup_database
from test_games import local_source

from backend.modules.analysis.library import LibraryFilters, read_library
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.analysis.overview import read_corpus
from backend.modules.analysis.store import AnalysisStore
from backend.modules.games.models import Game, Move


def record_corpus(store: AnalysisStore, template: Game, size: int) -> None:
    random = Random(42)
    for index in range(size):
        board = chess.Board()
        moves = []
        for ply in range(1, 61):
            if board.is_game_over():
                break
            played = random.choice(list(board.legal_moves))
            moves.append(Move(ply=ply, san=board.san(played), uci=played.uci()))
            board.push(played)
        game = template.model_copy(
            update={
                "id": uuid4(),
                "played_on": date(2026, 12, 1 + index % 20),
                "white_rating": 1200 + index % 1400,
                "time_control": "600+5" if index % 2 == 0 else "900+10",
                "included_in_diagnostics": index % 11 != 0,
                "primary_source": local_source(),
                "moves": tuple(moves),
            }
        )
        store.games.create(game)
        if index % 3 != 0 or board.is_game_over():
            continue
        run = store.create_run(spec(game))
        positions = [position(ply, source.uci) for ply, source in enumerate(moves)] + [
            position(len(moves), next(iter(board.legal_moves)).uci())
        ]
        store.append(
            run.id,
            EvidenceBatch(
                positions=positions,
                moves=[
                    move(ply, before, after, black=ply % 2 == 0)
                    for ply, (before, after) in enumerate(
                        zip(positions[:-1], positions[1:], strict=True), 1
                    )
                ],
                lifecycle=Lifecycle(status="completed", completed_at_ms=200),
            ),
        )


def benchmark(size: int) -> None:
    with TemporaryDirectory() as directory:
        db, queue, template = setup_database(Path(directory) / "library.sqlite3")
        store = queue.store
        store.games.delete(template.id)
        record_corpus(store, template, size)
        page_ms, page = measure(lambda: read_library(store, LibraryFilters()))
        combined = LibraryFilters(
            min_rating=1220,
            max_rating=2400,
            color="white",
            source="pgn",
            time_control="600+5",
            included=True,
            coverage="eligible",
            sort="rating",
        )
        filtered_ms, filtered = measure(lambda: read_library(store, combined))
        coverage_ms, _ = measure(lambda: read_library(store, LibraryFilters(coverage="eligible")))
        overview_ms, overview = measure(lambda: read_corpus(store))
        assert page.total == overview.total == size
        assert filtered.total > 0
        print(
            size,
            len(page.games),
            overview.eligible,
            page_ms,
            filtered_ms,
            coverage_ms,
            overview_ms,
            flush=True,
        )
        db.dispose()


if __name__ == "__main__":
    print("games page analyzed default_ms combined_ms coverage_ms overview_ms", flush=True)
    for size in (100, 1000, 5000):
        benchmark(size)
