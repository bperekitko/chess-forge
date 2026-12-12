import asyncio
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import chess
import pytest
import sqlalchemy as sa
from test_analysis_queue import setup_database
from test_standard_analysis import CONFIG, ENGINE, line, request, result

from backend.core.restore_gate import RestoreGate
from backend.modules.analysis import critical_policy
from backend.modules.analysis.critical import CriticalExecutor
from backend.modules.analysis.critical_policy import (
    Candidate,
    alternative_flags,
    compare_pair,
    screen,
    select,
)
from backend.modules.analysis.critical_state import GAME_MS, METHODOLOGY, CriticalCheckpoint
from backend.modules.analysis.models import (
    EngineConfiguration,
    MoveEvidence,
    PositionDraft,
    SearchLine,
)
from backend.modules.analysis.store import AnalysisError
from backend.modules.analysis.worker import Worker
from backend.modules.engines.analysis import Position, Result
from backend.modules.engines.releases import Releases
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore
from backend.modules.games.models import GameSource, Move


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("interruption", ["none", "recover", "pause", "cancel"])
async def test_same_root_revision_and_interrupted_reservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interruption: str
) -> None:
    engine, queue, sample = setup_database(tmp_path / "critical.sqlite3")
    game = sample.model_copy(
        update={
            "id": uuid4(),
            "initial_fen": chess.STARTING_FEN,
            "user_color": "white",
            "moves": (Move(ply=1, uci="e2e4", san="e4"),),
            "primary_source": GameSource(provider="pgn", original_pgn="1. e4 *"),
        }
    )
    queue.store.games.create(game)
    gate = RestoreGate()
    queue.store.gate = gate
    engines = Engines(EngineStore(engine), tmp_path, gate, Releases())
    worker = Worker(queue, engines, CriticalExecutor(queue.store))
    monkeypatch.setattr(engines, "analysis_selection", lambda: (ENGINE, Path("/unused")))
    monkeypatch.setattr("backend.modules.analysis.worker.thermal_channels", lambda: [])

    async def configuration(*args: object, **kwargs: object) -> EngineConfiguration:
        return CONFIG

    searches: list[tuple[int, str | None]] = []
    started = asyncio.Event()

    async def search(
        position: Position,
        *args: object,
        root_move: str | None = None,
        record_active_ms: Callable[[int], None] | None = None,
        **kwargs: object,
    ) -> Result:
        assert position.root_fen == chess.STARTING_FEN
        assert kwargs["expected"] == CONFIG
        depth = position.limits.depth
        assert depth is not None
        if depth == 18:
            return result(line("e7e5", wins=450) if position.moves else line("d2d4", wins=700))
        assert not position.moves and position.fen == chess.STARTING_FEN
        assert position.limits.time_ms == 5000 and position.multipv == 1
        assert kwargs["hard_deadline"] is True
        searches.append((depth, root_move))
        if interruption == "pause" and (depth, root_move) == (22, "e2e4") and not started.is_set():
            assert record_active_ms is not None
            started.set()
            try:
                await asyncio.Future()
            finally:
                record_active_ms(1400)
        score = line(root_move or "d2d4", wins=650 if root_move else 700)
        return result(score.model_copy(update={"depth": depth}))

    monkeypatch.setattr(engines.analysis, "standard_configuration", configuration)
    monkeypatch.setattr(engines.analysis, "run", search)
    job = queue.enqueue([request(game).model_copy(update={"methodology_version": METHODOLOGY})])[0]
    for _ in range(4):
        await asyncio.wait_for(worker.tick(), 5)
    assert searches == [(22, None)]
    first_evidence = queue.store.read(job.run.id)
    assert first_evidence is not None
    (committed_reference,) = [
        item for item in first_evidence.positions if item.purpose == "critical_reference"
    ]
    assert committed_reference.duration_ms == 500
    if interruption == "pause":
        tick = asyncio.create_task(worker.tick())
        await asyncio.wait_for(started.wait(), 5)
        queue.change(job.run.id, "pause", None)
        await asyncio.wait_for(tick, 5)
        paused = queue.get(job.run.id)
        assert isinstance(paused.checkpoint, dict)
        assert paused.checkpoint["consumed_ms"] == paused.checkpoint["reserved_ms"] == 1900
        assert paused.checkpoint["retry"] is True
        queue.validate_snapshot()
        await worker.resume(job.run.id)
    elif interruption in {"recover", "cancel"}:
        lease = uuid4()
        claimed = queue.claim(lease)
        assert claimed is not None and claimed.search_reserved
        queue.validate_snapshot()
        if interruption == "recover":
            queue.recover()
        else:
            queue.change(job.run.id, "cancel", None)
        assert searches == [(22, None)]
    if interruption != "cancel":
        for _ in range(3):
            await asyncio.wait_for(worker.tick(), 5)
        retries = [(22, "e2e4")] if interruption == "pause" else []
        assert searches == [(22, None), *retries, (22, "e2e4"), (24, None), (24, "e2e4")]
    job = queue.get(job.run.id)
    assert job.status == ("cancelled" if interruption == "cancel" else "completed")
    queue.validate_snapshot()
    queue.store.validate_snapshot()
    evidence = queue.store.read(job.run.id)
    assert evidence is not None
    move = evidence.moves[0]
    assert move.preliminary_classification == "blunder"
    assert job.run.coverage.moves_eligible == 1
    assert isinstance(job.checkpoint, dict)
    expected_ms = {"none": 2000, "recover": 7000, "pause": 3400, "cancel": 500}
    assert job.checkpoint["consumed_ms"] == expected_ms[interruption]
    assert committed_reference in evidence.positions
    if interruption == "cancel":
        assert job.checkpoint["reserved_ms"] == 5500
        assert move.verification_status == "unresolved"
        assert move.unresolved_reason == "job_cancelled"
    else:
        assert job.checkpoint["reserved_ms"] == expected_ms[interruption]
        assert move.verification_status == "verified"
        assert move.verified_classification == "inaccuracy"
        reference = next(
            item for item in evidence.positions if item.id == move.verification_reference_id
        )
        forced = next(item for item in evidence.positions if item.id == move.verification_id)
        assert reference.history_identity == forced.history_identity
        assert reference.requested_depth == forced.requested_depth == 24
        assert reference.root_move is None and forced.root_move == "e2e4"
        assert compare_pair(move, "e2e4", reference, forced) is not None
        assert (
            compare_pair(move, "e2e4", reference, forced.model_copy(update={"requested_depth": 22}))
            is None
        )
        assert (
            compare_pair(move, "e2e4", reference, forced.model_copy(update={"root_move": "d2d4"}))
            is None
        )
    with engine.begin() as connection:
        connection.execute(
            sa.update(queue.jobs).values(
                checkpoint=job.checkpoint
                | {
                    "consumed_ms": expected_ms[interruption] - 1,
                    "reserved_ms": (5500 if interruption == "cancel" else expected_ms[interruption])
                    - 1,
                }
            )
        )
    with pytest.raises(AnalysisError, match="disagrees"):
        queue.validate_snapshot()
    engine.dispose()


def test_candidate_priority_ply_deduplication_and_block_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, _, game = setup_database(tmp_path / "priority.sqlite3")
    total = 160
    game = game.model_copy(
        update={"moves": tuple(Move(ply=i, uci="e2e4", san="e4") for i in range(1, total + 1))}
    )
    moves = [
        MoveEvidence(
            ply=i,
            mover="white" if i % 2 else "black",
            before_id=uuid4(),
            after_id=uuid4(),
            classification_version="experimental-v1",
        )
        for i in range(1, total + 1)
    ]
    positions = dict.fromkeys(
        range(total + 1),
        PositionDraft(
            position_index=0,
            configuration=CONFIG,
            requested_depth=18,
            purpose="standard",
            eligibility="incomplete",
            incomplete_reason="fixture",
        ),
    )

    def screen(move: MoveEvidence, *args: object) -> Candidate:
        if move.ply == 80:
            return Candidate(move, ("mate_transition",), 0, 0)
        if move.ply % 80 > 8:
            return Candidate(move, ("unstable",), 0, 3)
        return Candidate(move, ("significant_mistake", "missed_opportunity"), 200, 1)

    monkeypatch.setattr(critical_policy, "screen", screen)
    selected, excluded = select(game, [*moves, moves[0]], positions)
    assert selected[0].move.ply == 80
    assert selected[1].move.mover == game.user_color
    assert len({candidate.move.ply for candidate in selected}) == len(selected) == 24
    assert len(excluded) == total - 24
    assert all(reason == "candidate_budget" for _, reason in excluded.values())
    assert sum(item.uncertain for item in selected if item.move.ply <= 80) <= 4
    last = CriticalCheckpoint(
        standard_position=uuid4(),
        candidates=[1],
        preliminary_ids=[uuid4()],
        reserved_ms=GAME_MS - 5000,
        consumed_ms=GAME_MS - 5000,
        search="alternatives",
    ).for_claim(uuid4())
    assert last.reserved_ms == GAME_MS and last.multipv3 == 1 and last.in_flight
    recovered = last.for_claim(uuid4())
    assert recovered.consumed_ms == GAME_MS and not recovered.in_flight
    assert recovered.charges[-1].estimated
    assert last.settle(450).reserved_ms == GAME_MS - 4550
    paused = last.settle(0).for_claim(uuid4())
    assert paused.in_flight and paused.multipv3 == 1 and paused.reserved_ms == GAME_MS
    engine.dispose()


def test_alternative_coverage_distinguishes_sample_from_legal_roots() -> None:
    first = SearchLine(rank=1, pv=["e2e4"], cp=0, wins=500, draws=0, losses=500, attained_depth=22)
    second = first.model_copy(update={"rank": 2, "pv": ["d2d4"], "wins": 400, "losses": 600})
    evidence = PositionDraft(
        position_index=0,
        configuration=CONFIG,
        purpose="critical_alternatives",
        requested_depth=22,
        attained_depth=22,
        multipv=2,
        eligibility="eligible",
        lines=[first, second],
    )
    assert alternative_flags(evidence, chess.Board(), "white") == (
        "one_defense_among_searched_moves",
    )
    incomplete = evidence.model_copy(update={"eligibility": "incomplete"})
    assert not alternative_flags(incomplete, chess.Board(), "white")


def test_screen_retains_successful_mate() -> None:
    board = chess.Board()
    for played in ("f2f3", "e7e5", "g2g4", "d8h4"):
        board.push_uci(played)
    assert board.is_checkmate()
    best = SearchLine(
        rank=1,
        pv=["d8h4"],
        mate=-1,
        mate_winner="black",
        wins=0,
        draws=0,
        losses=1000,
        attained_depth=18,
    )
    before = PositionDraft(
        position_index=3,
        configuration=CONFIG,
        purpose="standard",
        requested_depth=18,
        attained_depth=18,
        eligibility="eligible",
        lines=[best],
    )
    after = PositionDraft(
        position_index=4,
        configuration=CONFIG,
        purpose="standard",
        eligibility="eligible",
        terminal_outcome="black",
        terminal_reason="checkmate",
    )
    move = MoveEvidence(
        ply=4,
        mover="black",
        before_id=before.id,
        after_id=after.id,
        classification_version="experimental-v1",
        preliminary_classification="best",
    )
    candidate = screen(move, before, after, "d8h4")
    assert candidate is not None and candidate.flags == ("successful_mate",)


@pytest.mark.parametrize(
    ("start", "end", "played", "expected"),
    [
        (200, 100, "d2d4", True),
        (150, 50, "d2d4", True),
        (100, 0, "d2d4", True),
        (150, 150, "e2e4", True),
        (0, 0, "e2e4", False),
        (500, 400, "d2d4", True),
        (501, 401, "d2d4", False),
    ],
)
def test_defensive_screening_includes_already_losing_positions(
    start: int, end: int, played: str, expected: bool
) -> None:
    def position(index: int, root: str, wins: int) -> PositionDraft:
        return PositionDraft(
            position_index=index,
            configuration=CONFIG,
            purpose="standard",
            requested_depth=18,
            attained_depth=18,
            eligibility="eligible",
            lines=[
                SearchLine(
                    rank=1,
                    pv=[root],
                    cp=-150,
                    wins=wins,
                    draws=0,
                    losses=1000 - wins,
                    attained_depth=18,
                )
            ],
        )

    before, after = position(0, "e2e4", start), position(1, "e7e5", end)
    move = MoveEvidence(
        ply=1,
        mover="white",
        before_id=before.id,
        after_id=after.id,
        classification_version="experimental-v1",
    )
    candidate = screen(move, before, after, played)
    assert bool(candidate and "defensive_candidate" in candidate.flags) is expected
