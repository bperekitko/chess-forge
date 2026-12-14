"""Measure SQLite queue operations without engine searches."""

from collections.abc import Callable
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

import chess
from test_analysis_queue import request, setup_database

from backend.modules.analysis.performance import Timing
from backend.modules.analysis.queue import Step
from backend.modules.games.models import Move


def measure[T](operation: Callable[[], T], repeats: int = 7) -> tuple[float, T]:
    assert repeats > 0
    results = []
    for _ in range(repeats):
        start = perf_counter()
        result = operation()
        results.append((perf_counter() - start) * 1000)
    return round(median(results), 2), result


def benchmark(size: int) -> None:
    with TemporaryDirectory() as directory:
        db, queue, game = setup_database(Path(directory) / "bench.sqlite3")
        source = queue.store.source_fingerprint(game.id)
        spec = request(game)
        for duration in (100, 150):
            history = queue.enqueue_standard(spec, source)
            for index in range(len(game.moves) + 1):
                lease = uuid4()
                assert queue.claim(lease)
                assert queue.publish(
                    history.run.id,
                    lease,
                    Step(checkpoint=index, completed=index == len(game.moves)),
                    Timing(search_ms=duration),
                )
        fixtures = []
        for number in range(size):
            board = chess.Board()
            moves = []
            remaining = number
            for ply in range(1, 4):
                legal = list(board.legal_moves)
                remaining, choice = divmod(remaining, 20)
                move = legal[choice]
                moves.append(Move(ply=ply, san=board.san(move), uci=move.uci()))
                board.push(move)
            item = game.model_copy(
                update={
                    "id": uuid4(),
                    "moves": tuple(moves),
                    "primary_source": game.primary_source.model_copy(
                        update={"id": uuid4(), "external_id": f"live:{number + 1000}"}
                    ),
                }
            )
            queue.store.games.create(item)
            fixtures.append(request(item))
        for offset in range(0, size - 100, 100):
            queue.enqueue(fixtures[offset : offset + 100])
        admission, jobs = measure(lambda: queue.enqueue(fixtures[-100:]), 1)
        assert queue.status().counts["queued"] == size
        status, aggregate = measure(queue.status)
        page, _ = measure(lambda: queue.list_jobs(size // 2, 25))
        first_id = queue.list_jobs(2, 1)[0].run.id
        early, _ = measure(lambda: queue.get(first_id))
        last, job = measure(lambda: queue.get(jobs[-1].run.id))
        assert job.eta.elapsed == aggregate.eta.elapsed and aggregate.eta.active is not None
        with db.connect() as conn:
            eta, _ = measure(lambda: queue._scheduled(conn, False))
        print(size, admission, status, page, early, last, eta, flush=True)
        db.dispose()


if __name__ == "__main__":
    print("jobs admit_100 status page_25 first last eta (ms)", flush=True)
    for size in (100, 1000, 5000):
        benchmark(size)
