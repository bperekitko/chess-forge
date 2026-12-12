from pathlib import Path
from typing import Any
from uuid import uuid4

import chess
import chess.engine
import pytest
from test_analysis_queue import setup_database

from backend.core.restore_gate import RestoreGate
from backend.database.migration import migrate_database
from backend.modules.analysis.models import EngineConfiguration, EvidenceBatch
from backend.modules.analysis.queue import RequestSpec
from backend.modules.analysis.standard import (
    LIMITS,
    POLICIES,
    StandardExecutor,
    clock_fields,
    compare,
    loss_band,
    observation,
    phase,
    scored_line,
)
from backend.modules.analysis.store import AnalysisError
from backend.modules.analysis.worker import Worker
from backend.modules.backup.service import BackupService
from backend.modules.engines.analysis import (
    Limits,
    Line,
    Position,
    Result,
    SearchProtocol,
    line_from_info,
    scored_messages,
)
from backend.modules.engines.releases import Releases
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore, Installation
from backend.modules.games.models import Game, GameSource, Move

CONFIG = EngineConfiguration(threads=1, hash_mib=32, options={"UCI_ShowWDL": True})
ENGINE = Installation(
    id=uuid4(),
    origin="external",
    path="/unused",
    name="Stockfish 19",
    reported_version="19",
    sha256="a" * 64,
    validated_at=1,
)


def request(game: Game) -> RequestSpec:
    return RequestSpec(
        game_id=game.id,
        engine_name=ENGINE.name,
        engine_version="19",
        engine_sha256=ENGINE.sha256,
        configuration=CONFIG,
        search=LIMITS,
        priority=0,
        **POLICIES,
    )


def line(pv: str, *, cp: int = 0, wins: int = 500) -> Line:
    return Line(
        multipv=1,
        centipawns=cp,
        mate=None,
        mate_winner=None,
        score_bound=None,
        pv=[pv],
        depth=18,
        seldepth=22,
        nodes=1000,
        nps=2000,
        engine_time_seconds=0.5,
        native_wdl=(wins, 0, 1000 - wins),
    )


def result(score: Line) -> Result:
    return Result.model_construct(engine=ENGINE, lines=[score], duration_seconds=0.5)


@pytest.mark.parametrize(
    ("loss", "classification"),
    [
        (39, None),
        (40, "good"),
        (99, "good"),
        (100, "inaccuracy"),
        (199, "inaccuracy"),
        (200, "mistake"),
        (399, "mistake"),
        (400, "blunder"),
    ],
)
def test_inclusive_classification_edges(loss: int, classification: str | None) -> None:
    assert loss_band(loss) == classification


def test_native_wdl_perspective_bounds_and_incomplete_evidence() -> None:
    board = chess.Board()
    black_score = line_from_info(
        1,
        {
            "score": chess.engine.PovScore(chess.engine.Cp(30), chess.BLACK),
            "wdl": chess.engine.PovWdl(chess.engine.Wdl(500, 300, 200), chess.BLACK),
            "lowerbound": True,
            "depth": 18,
            "pv": [chess.Move.from_uci("e2e4")],
        },
    )
    score, reason = scored_line(board, black_score)
    assert (score.cp, score.wins, score.draws, score.losses) == (-30, 200, 300, 500)
    assert score.bound == "upper" and reason == "score_bound"
    cases: list[tuple[dict[str, Any], str]] = [
        ({"native_wdl": None}, "missing_or_invalid_native_wdl"),
        ({"native_wdl": (5, 10, 4)}, "missing_or_invalid_native_wdl"),
        ({"depth": 17}, "depth_shortfall"),
        ({"pv": ["e2e4", "e2e3"]}, "missing_or_invalid_pv"),
    ]
    for updates, expected in cases:
        _, reason = scored_line(board, line("e2e4").model_copy(update=updates))
        assert reason == expected


@pytest.mark.anyio
async def test_scored_messages_do_not_combine_wdl_with_a_later_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream = chess.engine.AnalysisResult()
    stream.post(
        {
            "score": chess.engine.PovScore(chess.engine.Cp(15), chess.WHITE),
            "wdl": chess.engine.PovWdl(chess.engine.Wdl(500, 300, 200), chess.WHITE),
            "depth": 17,
        }
    )
    stream.post(
        {
            "score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE),
            "depth": 18,
            "pv": [chess.Move.from_uci("e2e4")],
        }
    )
    stream.set_finished(chess.engine.BestMove(chess.Move.from_uci("e2e4"), None))

    async def analysis(*args: object, **kwargs: object) -> chess.engine.AnalysisResult:
        return stream

    protocol = SearchProtocol()
    monkeypatch.setattr(protocol, "analysis", analysis)
    messages = await scored_messages(protocol, chess.Board(), chess.engine.Limit(depth=18), 1)
    (item,) = messages
    line = line_from_info(1, item)
    assert line.centipawns == 20
    assert line.native_wdl is None


def test_automatic_outcomes_use_history_and_ignore_declared_result(tmp_path: Path) -> None:
    engine, queue, game = setup_database(tmp_path / "terminal.sqlite3")
    run = queue.enqueue([request(game)])[0].run
    board = chess.Board()
    repetition = ("g1f3", "g8f6", "f3g1", "f6g8")
    for move in repetition * 2:
        board.push_uci(move)
    assert board.can_claim_threefold_repetition()
    missing = observation(board, run, 8, None)
    assert missing.terminal_outcome is None and missing.eligibility == "incomplete"
    for move in repetition * 2:
        board.push_uci(move)
    terminal = observation(board, run, 16, None)
    assert (terminal.terminal_outcome, terminal.terminal_reason) == ("draw", "fivefold_repetition")
    board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    terminal = observation(board, run, 0, None)
    assert (terminal.terminal_outcome, terminal.terminal_reason) == ("white", "checkmate")
    assert terminal.lines == [] and terminal.eligibility == "eligible"
    assert phase(board) == "endgame"
    engine.dispose()


def test_clock_derivation_requires_matched_native_samples(tmp_path: Path) -> None:
    engine, _, game = setup_database(tmp_path / "clock.sqlite3")
    clocks = [30000, 30000, 30200, 30200, 30400, 30300]
    board = chess.Board()
    moves = []
    for ply, (uci, clock) in enumerate(
        zip(("e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"), clocks, strict=True), 1
    ):
        moves.append(
            Move(
                ply=ply, uci=uci, san=board.san(board.parse_uci(uci)), clock_remaining_ms=clock * 10
            )
        )
        board.push_uci(uci)
    game = game.model_copy(
        update={
            "time_control": "300+5",
            "initial_clock_ms": 300000,
            "increment_ms": 5000,
            "moves": tuple(moves),
        }
    )
    assert game.primary_source.provider == "chess_com"
    chess_com_clock = clock_fields(game, 5)
    assert chess_com_clock["clock_after_ms"] == 304000
    assert chess_com_clock.get("thinking_ms") is None
    lichess = game.primary_source.model_copy(
        update={
            "provider": "lichess",
            "source_metadata": {
                "provider": {
                    "clock": {"initial": 300, "increment": 5},
                    "swissTour": {"id": "test"},
                    "clocks": clocks,
                }
            },
        }
    )
    game = game.model_copy(update={"primary_source": lichess})
    assert clock_fields(game, 1).get("thinking_ms") is None
    assert clock_fields(game, 5)["thinking_ms"] == 3000
    assert clock_fields(game, 5)["clock_validity"] == "valid"
    assert clock_fields(game, 6).get("thinking_ms") is None
    engine.dispose()


@pytest.mark.anyio
async def test_custom_black_start_adjacent_reuse_resume_and_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, offline, game = setup_database(tmp_path / "standard.sqlite3")
    game = game.model_copy(
        update={
            "id": uuid4(),
            "initial_fen": chess.STARTING_FEN.replace(" w ", " b "),
            "moves": (Move(ply=1, uci="e7e5", san="e5"), Move(ply=2, uci="e2e4", san="e4")),
        }
    )
    game = game.model_copy(
        update={
            "primary_source": GameSource(provider="pgn", original_pgn="1... e5 2. e4 *"),
        }
    )
    offline.store.games.create(game)
    gate = RestoreGate()
    offline.store.gate = gate
    engines = Engines(EngineStore(engine), tmp_path, gate, Releases())
    executor = StandardExecutor(offline.store)
    worker = Worker(offline, engines, executor)
    monkeypatch.setattr(engines, "analysis_selection", lambda: (ENGINE, Path("/unused")))
    monkeypatch.setattr("backend.modules.analysis.worker.thermal_channels", lambda: [])
    effective = CONFIG
    searched: list[list[str]] = []

    async def configuration(*args: object, **kwargs: object) -> EngineConfiguration:
        return effective

    async def search(position: Position, *args: object, **kwargs: object) -> Result:
        assert kwargs["expected"] == CONFIG
        assert position.root_fen == game.initial_fen
        assert position.limits == Limits(depth=18, time_ms=5000)
        searched.append(position.moves)
        scores = [
            line("e7e5", wins=400),
            line("e2e4", cp=80, wins=550),
            line("g8f6", cp=20, wins=500),
        ]
        return result(scores[len(position.moves)])

    monkeypatch.setattr(engines.analysis, "standard_configuration", configuration)
    monkeypatch.setattr(engines.analysis, "run", search)
    job = offline.enqueue([request(game)])[0]

    def unexpected_summary(*args: object) -> None:
        pytest.fail("A worker checkpoint must not load accumulated coverage.")

    with monkeypatch.context() as checkpoint:
        checkpoint.setattr(offline.store, "_summary", unexpected_summary)
        await worker.tick()
    assert offline.claim(uuid4()) is not None
    offline.recover()
    await worker.tick()
    offline.change(job.run.id, "pause", None)
    effective = CONFIG.model_copy(update={"hash_mib": 64})
    with pytest.raises(AnalysisError, match="settings differ"):
        await worker.resume(job.run.id)
    effective = CONFIG
    await worker.resume(job.run.id)
    await worker.tick()
    evidence = offline.store.read(job.run.id)
    assert evidence is not None and evidence.run.status == "completed"
    assert searched == [[], ["e7e5"], ["e7e5", "e2e4"]]
    black, white = evidence.moves
    assert black.after_id == white.before_id
    assert (black.mover, black.cp_change, black.expected_loss) == ("black", -80, 0.15)
    assert (white.mover, white.cp_change, white.expected_loss) == ("white", -60, 0.05)
    assert (black.preliminary_classification, white.preliminary_classification) == (
        "mistake",
        "inaccuracy",
    )
    assert black.phase == "opening"
    assert evidence.run.coverage.positions_eligible == 3
    assert evidence.run.coverage.moves_eligible == 2

    incomplete = evidence.positions[2].model_copy(update={"eligibility": "incomplete"})
    board = chess.Board(game.initial_fen)
    board.push_uci("e7e5")
    unresolved = compare(game, board, 2, evidence.positions[1], incomplete)
    assert unresolved.expected_loss is None
    assert unresolved.verification_status == "unresolved"
    engine.dispose()


@pytest.mark.parametrize("mate_transition", [False, True])
def test_same_root_comparisons_remain_pending(tmp_path: Path, mate_transition: bool) -> None:
    engine, queue, game = setup_database(tmp_path / "pending.sqlite3")
    run = queue.enqueue([request(game)])[0].run
    board = chess.Board(game.initial_fen)
    before = observation(board, run, 0, result(line("d2d4")))
    board.push_uci(game.moves[0].uci)
    score = line("e7e5")
    if mate_transition:
        score = score.model_copy(update={"centipawns": None, "mate": 3, "mate_winner": "white"})
    after = observation(board, run, 1, result(score))
    board.pop()
    move = compare(game, board, 1, before, after)
    assert move.verification_status == "pending"
    assert move.preliminary_classification is None
    assert move.unresolved_reason is None
    engine.dispose()


def test_upgrade_reopens_only_provisional_standard_comparisons(tmp_path: Path) -> None:
    path = tmp_path / "verification.sqlite3"
    engine, queue, game = setup_database(path, revision="0018_queue_controls")
    legacy = [
        ("equivalence_requires_same_root_evidence", "pending"),
        ("mate_transition_requires_same_root_evidence", "pending"),
        ("ineligible_adjacent_evidence", "unresolved"),
    ]
    runs = []
    for version, (reason, _) in enumerate(legacy, 1):
        run = queue.enqueue([request(game).model_copy(update={"engine_version": str(version)})])[
            0
        ].run
        board = chess.Board(game.initial_fen)
        before = observation(board, run, 0, result(line("d2d4")))
        board.push_uci(game.moves[0].uci)
        after = observation(board, run, 1, result(line("e7e5")))
        board.pop()
        move = compare(game, board, 1, before, after).model_copy(
            update={"verification_status": "unresolved", "unresolved_reason": reason}
        )
        queue.store.append(run.id, EvidenceBatch(positions=[before, after], moves=[move]))
        runs.append(run.id)

    backups = BackupService(path)
    try:
        migrate_database(engine, path, before_upgrade=lambda: backups.create("pre-update"))
    finally:
        backups.close()
    for run_id, (reason, expected) in zip(runs, legacy, strict=True):
        evidence = queue.store.read(run_id)
        assert evidence is not None
        (move,) = evidence.moves
        assert move.verification_status == expected
        assert move.unresolved_reason == (reason if expected == "unresolved" else None)
    engine.dispose()
