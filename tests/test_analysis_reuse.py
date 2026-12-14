import asyncio
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import chess
import pytest
import sqlalchemy as sa
from test_analysis_queue import setup_database
from test_standard_analysis import CONFIG, ENGINE, line, request, result

from backend.app import initialize
from backend.core.restore_gate import RestoreGate
from backend.modules.analysis.critical import CriticalExecutor
from backend.modules.analysis.critical_state import METHODOLOGY
from backend.modules.analysis.models import AnalysisRun, EvidenceBatch, Lifecycle
from backend.modules.analysis.standard import observation
from backend.modules.analysis.worker import Worker
from backend.modules.backup.service import BackupService
from backend.modules.engines.analysis import Position, Result
from backend.modules.engines.releases import Releases
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore
from backend.modules.games.models import GameSource, Move


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize(
    "finalized,eligible,versioned",
    [(True, True, True), (False, True, True), (True, False, True), (True, True, False)],
)
def test_reuse_identity(tmp_path: Path, finalized: bool, eligible: bool, versioned: bool) -> None:
    db, queue, sample = setup_database(tmp_path / "reuse.sqlite3")
    store = queue.store
    prefix = ("g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1", "f6g8")
    other = ("g1f3", "g8f6", "f3h4", "f6h5", "h4f3", "h5f6", "f3g1", "f6g8")

    def game_with_history(history: tuple[str, ...]) -> tuple[AnalysisRun, chess.Board]:
        board = chess.Board()
        moves = []
        for ply, uci in enumerate(history, 1):
            move = board.parse_uci(uci)
            moves.append(Move(ply=ply, uci=uci, san=board.san(move)))
            board.push(move)
        game = sample.model_copy(
            update={
                "id": uuid4(),
                "initial_fen": chess.STARTING_FEN,
                "moves": tuple(moves),
                "primary_source": GameSource(provider="pgn", original_pgn="*"),
            }
        )
        store.games.create(game)
        run = queue.enqueue([request(game)])[0].run
        return run, board

    source, board = game_with_history(prefix)
    target, different_board = game_with_history(other)
    assert board.fen() == different_board.fen()
    assert board.is_repetition(3) and not different_board.is_repetition(3)
    assert board.copy(stack=False).fen() == board.fen()
    protocol = "uci-newgame-standard-v1"
    draft = observation(board, source, len(prefix), result(line("e2e4")) if eligible else None)
    draft = draft.model_copy(update={"search_protocol": protocol})
    store.append(
        source.id,
        EvidenceBatch(
            positions=[draft if versioned else draft.model_copy(update={"search_protocol": None})],
            lifecycle=Lifecycle(status="completed", completed_at_ms=source.created_at_ms)
            if finalized
            else None,
        ),
    )
    hit = store.reusable_search(target, board, draft.model_copy(update={"purpose": "other"}))
    if finalized and eligible and versioned:
        assert hit is not None and hit.reuse_origin is not None
        assert hit.reuse_origin.position_id == draft.id and hit.lines == draft.lines
        assert hit.reuse_origin.purpose == draft.purpose and hit.purpose == "other"
    else:
        assert hit is None
    assert store.reusable_search(target, different_board, draft) is None
    assert store.reusable_search(target, board.copy(stack=False), draft) is None
    for changes in (
        {"configuration": CONFIG.model_copy(update={"threads": 2})},
        {"configuration": CONFIG.model_copy(update={"hash_mib": 64})},
        {"configuration": CONFIG.model_copy(update={"options": {"UCI_ShowWDL": False}})},
        {"search_protocol": "uci-newgame-critical-v1"},
        {"requested_depth": 22},
        {"time_ms": 4000},
        {"node_limit": 1000},
        {"multipv": 2},
        {"root_move": "e2e4"},
    ):
        assert store.reusable_search(target, board, draft.model_copy(update=changes)) is None
    for changes in (
        {"engine_sha256": "b" * 64},
        {"engine_version": "20"},
        {"methodology_version": "different"},
        {"evaluation_version": "different"},
        {"classification_version": "different"},
    ):
        assert store.reusable_search(target.model_copy(update=changes), board, draft) is None
    db.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("delete_game", [False, True])
async def test_worker_reuses_both_phases_and_preserves_origin_after_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delete_game: bool
) -> None:
    path = tmp_path / "reuse.sqlite3"
    db, queue, sample = setup_database(path)
    store = queue.store
    source = sample.model_copy(
        update={
            "id": uuid4(),
            "initial_fen": chess.STARTING_FEN,
            "user_color": "white",
            "moves": (Move(ply=1, uci="e2e4", san="e4"),),
            "primary_source": GameSource(provider="pgn", original_pgn="1. e4 *"),
        }
    )
    target = source.model_copy(
        update={
            "id": uuid4(),
            "primary_source": GameSource(provider="pgn", original_pgn="1. e4 *"),
        }
    )
    store.games.create(source)
    store.games.create(target)
    gate = RestoreGate()
    store.gate = gate
    engines = Engines(EngineStore(db), tmp_path, gate, Releases())
    worker = Worker(queue, engines, CriticalExecutor(store))
    monkeypatch.setattr(engines, "analysis_selection", lambda: (ENGINE, Path("/unused")))
    monkeypatch.setattr("backend.modules.analysis.worker.thermal_channels", lambda: [])
    calls: list[tuple[int | None, str | None]] = []

    async def configuration(*args: object, **kwargs: object) -> object:
        return CONFIG

    async def search(
        position: Position,
        *args: object,
        root_move: str | None = None,
        record_wall_ms: Callable[[float], None] | None = None,
        **kwargs: object,
    ) -> Result:
        depth = position.limits.depth
        calls.append((depth, root_move))
        assert record_wall_ms is not None
        record_wall_ms(500)
        if position.moves:
            score = line("e7e5", wins=450)
        else:
            score = line(root_move or "d2d4", wins=650 if root_move else 700)
        return result(score.model_copy(update={"depth": depth}))

    monkeypatch.setattr(engines.analysis, "standard_configuration", configuration)
    monkeypatch.setattr(engines.analysis, "run", search)

    async def complete() -> None:
        for _ in range(10):
            await asyncio.wait_for(worker.tick(), 5)

    original = queue.enqueue_standard(
        request(source).model_copy(update={"methodology_version": METHODOLOGY}),
        store.source_fingerprint(source.id),
    )
    await complete()
    original = queue.get(original.run.id)
    assert original.status == "completed" and original.reuse.misses == len(calls) == 6
    assert original.performance.standard.search_ms == 1000
    assert original.performance.critical.search_ms == 2000
    assert original.progress.standard.completed == original.progress.standard.total == 2
    assert original.progress.critical is not None
    assert original.progress.critical.completed == original.progress.critical.total == 1
    original_evidence = store.read(original.run.id)
    assert original_evidence is not None

    spec = request(target).model_copy(update={"methodology_version": METHODOLOGY})
    reused = queue.enqueue_standard(spec, store.source_fingerprint(target.id))
    await complete()
    reused = queue.get(reused.run.id)
    assert reused.status == "completed" and reused.reuse.misses == 0
    assert reused.reuse.hits == reused.reuse.avoided_searches == len(calls) == 6
    assert reused.reuse.avoided_search_ms == 3000
    assert reused.reuse.net_search_ms == pytest.approx(3000 - reused.reuse.lookup_ms)
    assert reused.performance.standard.search_ms == reused.performance.critical.search_ms == 0
    assert reused.performance.standard.hits == 2
    assert reused.performance.critical.hits == 4
    assert reused.performance.standard.reuse_ms + reused.performance.critical.reuse_ms == (
        pytest.approx(reused.reuse.lookup_ms)
    )
    evidence = store.read(reused.run.id)
    assert evidence is not None and evidence.moves[0].verified_classification == "inaccuracy"
    assert all(
        p.reuse_origin and p.reuse_origin.run_id == original.run.id for p in evidence.positions
    )
    assert store.read(original.run.id) == original_evidence
    store.validate_snapshot()
    queue.validate_snapshot()

    if delete_game:
        assert store.delete_game(source.id)
    else:
        with db.begin() as connection:
            connection.execute(sa.delete(store.runs).where(store.runs.c.id == original.run.id))
    assert store.read(original.run.id) is None
    store.validate_snapshot()
    queue.validate_snapshot()

    backup = BackupService(path)
    try:
        saved = backup.create("manual")
        preview = backup.prepare(backup.listed(saved.id), initialize)
        backup.restore(preview.token, db)
    finally:
        backup.close()
    assert store.read(reused.run.id) == evidence
    assert queue.get(reused.run.id).performance == reused.performance

    again = queue.enqueue_standard(spec, store.source_fingerprint(target.id))
    await complete()
    copied = store.read(again.run.id)
    assert copied is not None
    assert {p.search_identity: p.reuse_origin for p in copied.positions} == {
        p.search_identity: p.reuse_origin for p in evidence.positions
    }
    assert len(calls) == 6

    if delete_game:
        fresh = queue.enqueue_standard(spec, store.source_fingerprint(target.id), fresh=True)
    else:
        fresh = queue.change(reused.run.id, "reanalyze", None)
    assert fresh.fresh
    await complete()
    fresh = queue.get(fresh.run.id)
    assert fresh.status == "completed" and len(calls) == 12
    assert fresh.reuse.hits == fresh.reuse.misses == 0
    store.validate_snapshot()
    queue.validate_snapshot()
    db.dispose()
