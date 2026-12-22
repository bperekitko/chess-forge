import asyncio
from collections.abc import Iterator
from datetime import date
from functools import partial
from pathlib import Path
from threading import Event
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from test_games import INITIAL_FEN, local_source, profile_id, sample_game
from test_planner import DAY, SETUP, mission, plan

from backend.app import initialize
from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database, migration_config
from backend.modules.analysis.models import (
    AnalysisRun,
    CriticalEvidence,
    EngineConfiguration,
    EvidenceBatch,
    Lifecycle,
    MoveEvidence,
    MoveVerification,
    PositionDraft,
    RunSpec,
    SearchLimits,
    SearchLine,
)
from backend.modules.analysis.store import (
    AnalysisError,
    AnalysisStore,
    position_record,
    source_boards,
)
from backend.modules.backup.archive import BackupError
from backend.modules.backup.service import BackupService
from backend.modules.games.models import Game, Move
from backend.modules.games.store import GameStore, content_key
from backend.modules.planner.models import TrainingPlan
from backend.modules.profile.schema import Configuration
from backend.modules.session.models import ExerciseCommand, ExerciseRecord, StartSession

REVISION = "0027_guided_training"
PREVIOUS = "0014_engine_resources"
CONFIG = EngineConfiguration(threads=2, hash_mib=256, options={"UCI_ShowWDL": True})
SHA = "a" * 64


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def add_profile(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("INSERT INTO user_profile (id, slot, display_name) VALUES (:id, 1, 'Player')"),
            {"id": uuid4().hex},
        )


@pytest.fixture
def database(tmp_path: Path) -> Iterator[tuple[Engine, AnalysisStore, Game]]:
    path = tmp_path / "analysis.sqlite3"
    engine = create_database_engine(path)
    migrate_database(engine, path)
    add_profile(engine)
    games = GameStore(engine)
    initialize(engine)
    game = sample_game(profile_id(engine))
    games.create(game)
    try:
        yield engine, AnalysisStore(games), game
    finally:
        engine.dispose()


def spec(game: Game, *, engine_version: str = "19") -> RunSpec:
    return RunSpec(
        game_id=game.id,
        engine_name="Stockfish",
        engine_version=engine_version,
        engine_sha256=SHA,
        configuration=CONFIG,
        search=SearchLimits(requested_depth=16),
        methodology_version="analysis-v1",
        evaluation_version="eval-v1",
        classification_version="class-v1",
        created_at_ms=100,
    )


def position(
    index: int, pv: str, *, cp: int = 0, root_move: str | None = None, depth: int = 16
) -> PositionDraft:
    return PositionDraft(
        position_index=index,
        configuration=CONFIG,
        requested_depth=depth,
        attained_depth=depth,
        purpose="verification" if root_move else "standard",
        root_move=root_move,
        duration_ms=0,
        nodes=0,
        eligibility="eligible",
        lines=[SearchLine(rank=1, pv=[pv], cp=cp, wins=250, draws=500, losses=250)],
    )


def move(ply: int, before: PositionDraft, after: PositionDraft, *, black: bool) -> MoveEvidence:
    return MoveEvidence(
        ply=ply,
        mover="black" if black else "white",
        before_id=before.id,
        after_id=after.id,
        classification_version="class-v1",
    )


def test_runs_share_adjacency_but_keep_independent_searches(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    engine, store, game = database
    run = store.create_run(spec(game))
    other = store.create_run(spec(game, engine_version="18"))
    a, b, c = position(0, "e2e4"), position(1, "e7e5"), position(2, "g1f3")
    repeat = position(0, "d2d4", cp=12)
    verify = position(0, "e2e4", root_move="e2e4", depth=22)
    reference = position(0, "d2d4", depth=22)
    multipv = PositionDraft(
        position_index=0,
        configuration=CONFIG,
        requested_depth=16,
        attained_depth=16,
        purpose="standard",
        multipv=2,
        eligibility="eligible",
        lines=[a.lines[0], a.lines[0].model_copy(update={"rank": 2, "pv": ["d2d4"]})],
    )
    first = MoveEvidence(
        **move(1, a, b, black=False).model_dump(
            exclude={
                "verification_id",
                "verification_reference_id",
                "verification_status",
                "expected_loss",
                "cp_change",
                "clock_after_ms",
                "thinking_ms",
                "clock_validity",
                "clock_provenance",
            }
        ),
        verification_id=verify.id,
        verification_reference_id=reference.id,
        verification_status="verified",
        expected_loss=0.0,
        cp_change=0,
        clock_after_ms=0,
        thinking_ms=0,
        clock_validity="valid",
        clock_provenance="test-clock",
    )
    candidate = CriticalEvidence(
        position_index=0,
        position_id=a.id,
        move_ply=1,
        flag="significant",
        flag_version="v1",
        provenance="fixture",
        severity="high",
    )
    rejected = candidate.model_copy(
        update={
            "id": uuid4(),
            "verification_id": verify.id,
            "verification_reference_id": reference.id,
            "verification_status": "rejected",
            "reason": "Recheck found a smaller loss.",
            "supersedes_id": candidate.id,
        }
    )
    store.append(
        run.id,
        EvidenceBatch(
            positions=[a, b, c, repeat, verify, reference, multipv],
            moves=[first, move(2, b, c, black=True)],
            critical=[candidate, rejected],
            lifecycle=Lifecycle(status="completed", started_at_ms=100, completed_at_ms=101),
        ),
    )
    historical = store.read(run.id)
    assert historical is not None and historical.run.coverage.comparable
    assert historical.moves[0].after_id == historical.moves[1].before_id == b.id
    assert historical.moves[0].clock_after_ms == 0
    assert set(r.verification_status for r in historical.critical) == {"pending", "rejected"}
    assert next(r for r in historical.critical if r.id == rejected.id).supersedes_id == candidate.id
    store.validate_snapshot()
    original = next(row for row in historical.positions if row.id == a.id)
    assert original.duration_ms == 0
    assert {row.id for row in store.find_search(original.search_identity)} == {a.id, repeat.id}
    assert {r.id for r in store.history(game.id)} == {run.id, other.id}
    assert store.read(other.id) is not None
    with pytest.raises(AnalysisError, match="incomplete run"):
        store.append(run.id, EvidenceBatch(positions=[position(0, "d2d4")]))
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO engine_installation (id, origin, path, name, sha256, "
                "validated_at, needs_validation) "
                "VALUES (:id,'external','/stockfish','Stockfish',"
                ":sha,0,0)"
            ),
            {"id": uuid4().hex, "sha": SHA},
        )
        connection.execute(text("UPDATE engine_installation SET name='New engine'"))
        connection.execute(text("DELETE FROM engine_installation"))
    assert store.games.set_diagnostic_inclusion(game.id, included=False)
    assert store.read(run.id) == historical
    assert store.delete_game(game.id)
    assert store.history(game.id) == []
    with engine.connect() as connection:
        for table in (
            "analysis_run",
            "analysis_position",
            "analysis_line",
            "analysis_move",
            "analysis_critical",
        ):
            assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        assert connection.scalar(text("SELECT count(*) FROM chess_com_suppression")) == 1


def test_custom_black_start_and_history_distinguish_equal_fens(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, white_game = database
    black_game = Game(
        profile_id=white_game.profile_id,
        user_color="black",
        initial_fen=INITIAL_FEN.replace(" w ", " b "),
        primary_source=local_source(),
        moves=(Move(ply=1, uci="e7e5", san="e5"),),
    )
    store.games.create(black_game)
    run = store.create_run(spec(black_game))
    a, b = position(0, "e7e5"), position(1, "g1f3")
    with pytest.raises(AnalysisError, match="Mover color"):
        store.append(run.id, EvidenceBatch(positions=[a, b], moves=[move(1, a, b, black=False)]))
    partial = store.read(run.id)
    assert partial is not None and not partial.positions
    store.append(run.id, EvidenceBatch(positions=[a, b], moves=[move(1, a, b, black=True)]))
    result = store.read(run.id)
    assert result is not None and result.moves[0].mover == "black"
    equivalent = Game(
        profile_id=white_game.profile_id,
        user_color="white",
        initial_fen=result.positions[1].fen,
        primary_source=local_source(),
    )
    store.games.create(equivalent)
    independent = store.create_run(spec(equivalent))
    store.append(independent.id, EvidenceBatch(positions=[position(0, "g1f3")]))
    read = store.read(independent.id)
    assert read is not None
    assert read.positions[0].fen == result.positions[1].fen
    assert read.positions[0].history_identity != result.positions[1].history_identity
    assert read.positions[0].search_identity != result.positions[1].search_identity


def test_reference_mismatch_and_invalid_pv_roll_back(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    engine, store, game = database
    a, b = position(0, "e2e4"), position(1, "e7e5")
    run, other = (store.create_run(spec(game)) for _ in range(2))
    outsider = Game(
        profile_id=game.profile_id,
        user_color="white",
        initial_fen=INITIAL_FEN,
        primary_source=local_source(),
    )
    store.games.create(outsider)
    foreign = store.create_run(spec(outsider))
    store.append(run.id, EvidenceBatch(positions=[a]))
    store.append(other.id, EvidenceBatch(positions=[b]))
    foreign_position = position(0, "e2e4")
    store.append(foreign.id, EvidenceBatch(positions=[foreign_position]))
    for illegal in (move(1, a, b, black=False), move(1, foreign_position, b, black=False)):
        with pytest.raises(AnalysisError, match="expected position"):
            store.append(run.id, EvidenceBatch(moves=[illegal]))
    with pytest.raises(ValueError, match="illegal uci"):
        store.append(run.id, EvidenceBatch(positions=[position(1, "e7e5"), position(1, "e2e5")]))
    after = store.read(run.id)
    assert after is not None and [row.id for row in after.positions] == [a.id]
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                store.moves.insert().values(
                    run_id=run.id,
                    game_id=game.id,
                    ply=1,
                    **move(1, a, b, black=False).model_dump(exclude={"ply"}),
                )
            )


def test_exact_mate_and_partial_bounded_evidence(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, game = database
    opening = store.create_run(spec(game))
    partial = PositionDraft(
        position_index=0,
        configuration=CONFIG,
        requested_depth=16,
        eligibility="ineligible",
        purpose="standard",
        incomplete_reason="depth shortfall",
        attained_depth=10,
        lines=[SearchLine(rank=1, cp=0, bound="upper", pv=["e2e4"])],
    )
    missing = PositionDraft(
        position_index=1,
        configuration=CONFIG,
        time_ms=250,
        purpose="standard",
        eligibility="incomplete",
        incomplete_reason="No scored response.",
    )
    store.append(opening.id, EvidenceBatch(positions=[partial, missing]))
    store.update_lifecycle(
        opening.id,
        Lifecycle(
            status="failed",
            started_at_ms=101,
            completed_at_ms=102,
            failure="UCI process ended",
        ),
    )
    failed = store.read(opening.id)
    assert failed is not None and failed.run.status == "failed"
    assert failed.positions[0].lines[0].bound == "upper"
    assert failed.positions[0].lines[0].cp == 0 and failed.positions[0].lines[0].wins is None
    assert failed.positions[1].lines == [] and failed.positions[1].nodes is None
    mate = Game(
        profile_id=game.profile_id,
        user_color="white",
        primary_source=local_source(),
        initial_fen="7k/5Q2/6K1/8/8/8/8/8 w - - 0 1",
        moves=(Move(ply=1, uci="f7g7", san="Qg7#"),),
    )
    store.games.create(mate)
    run = store.create_run(spec(mate))
    a = position(0, "f7g7").model_copy(
        update={
            "lines": [
                SearchLine(
                    rank=1, pv=["f7g7"], mate=1, mate_winner="white", wins=1000, draws=0, losses=0
                )
            ]
        }
    )
    terminal = PositionDraft(
        position_index=1,
        configuration=CONFIG,
        purpose="terminal",
        eligibility="eligible",
        terminal_outcome="white",
        terminal_reason="checkmate",
    )
    with pytest.raises(AnalysisError, match="disagrees"):
        store.append(
            run.id,
            EvidenceBatch(positions=[terminal.model_copy(update={"terminal_outcome": "black"})]),
        )
    store.append(
        run.id,
        EvidenceBatch(
            positions=[a, terminal],
            moves=[move(1, a, terminal, black=False)],
            lifecycle=Lifecycle(status="completed", completed_at_ms=103),
        ),
    )
    store.validate_snapshot()
    found = store.read(run.id)
    assert found is not None and found.positions[1].attained_depth is None
    assert found.positions[1].terminal_outcome == "white" and found.positions[1].lines == []


def test_pending_move_can_receive_one_verification_preserving_preliminary_evidence(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, game = database
    run = store.create_run(spec(game))
    a, b = position(0, "e2e4"), position(1, "e7e5")
    preliminary = move(1, a, b, black=False).model_copy(
        update={"preliminary_classification": "mistake"}
    )
    store.append(run.id, EvidenceBatch(positions=[a, b], moves=[preliminary]))
    verified = position(0, "e2e4", root_move="e2e4", depth=22)
    reference = position(0, "d2d4", depth=22)
    result = MoveVerification(
        ply=1,
        verification_id=verified.id,
        verification_reference_id=reference.id,
        verification_status="verified",
        verified_classification="good",
    )
    store.append(run.id, EvidenceBatch(positions=[verified, reference], verifications=[result]))
    evidence = store.read(run.id)
    assert evidence is not None
    assert evidence.moves[0].preliminary_classification == "mistake"
    assert evidence.moves[0].verified_classification == "good"
    assert evidence.moves[0].before_id == a.id
    with pytest.raises(AnalysisError, match="pending move"):
        store.append(run.id, EvidenceBatch(verifications=[result]))


@pytest.mark.parametrize(
    "data",
    [
        {"wins": 990, "draws": 0, "losses": 0},
        {"wins": 1000},
        {"wins": -1, "draws": 1001, "losses": 0},
        {"cp": 0, "mate": 2, "mate_winner": "white"},
        {"mate": 0, "mate_winner": "white"},
        {"mate": -1, "mate_winner": "white"},
        {"bound": "lower"},
        {"rank": 0},
    ],
)
def test_bad_score_forms(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SearchLine.model_validate({"rank": 1, **data})


@pytest.mark.anyio
async def test_live_repository_uses_restore_admission(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, game = database
    gate = RestoreGate()
    live = AnalysisStore(store.games, gate)
    async with gate.enter(exclusive=True):
        with pytest.raises(AnalysisError, match="restoration"):
            await live.admitted(partial(live.create_run, spec(game)))
    created = await live.admitted(partial(live.create_run, spec(game)))
    assert created.game_id == game.id


@pytest.mark.anyio
async def test_cancellation_keeps_restore_gate_until_database_worker_exits(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, _ = database
    gate = RestoreGate()
    live = AnalysisStore(store.games, gate)
    started, release = Event(), Event()

    def operation() -> None:
        started.set()
        release.wait(5)

    work = asyncio.create_task(live.admitted(operation))
    try:
        assert await asyncio.to_thread(started.wait, 5)
        work.cancel()
        await asyncio.sleep(0)
        assert not work.done() and gate.active == 1
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await work
    async with gate.enter(exclusive=True) as granted:
        assert granted and gate.active == 0


def test_backup_restore_export_and_semantic_validation(
    database: tuple[Engine, AnalysisStore, Game],
    tmp_path: Path,
) -> None:
    engine, store, game = database
    backup = BackupService(tmp_path / "analysis.sqlite3")
    runs = [store.create_run(spec(game, engine_version=v)) for v in ("18", "19")]
    a, b = position(0, "e2e4"), position(1, "e7e5")
    store.append(
        runs[0].id,
        EvidenceBatch(
            positions=[a, b],
            moves=[move(1, a, b, black=False)],
            critical=[
                CriticalEvidence(
                    position_index=0,
                    position_id=a.id,
                    move_ply=1,
                    flag="example",
                    flag_version="v1",
                    provenance="backup fixture",
                )
            ],
        ),
    )
    store.append(runs[1].id, EvidenceBatch(positions=[position(0, "e2e4")]))
    store.update_lifecycle(
        runs[0].id,
        Lifecycle(
            status="cancelled",
            completed_at_ms=102,
            incomplete_reason="cancelled in fixture",
        ),
    )
    document = backup.export(engine)
    assert document["schema_revision"] == REVISION
    tables = document["tables"]
    assert isinstance(tables, dict)
    assert {row["engine_version"] for row in tables["analysis_run"]} == {"18", "19"}
    assert len(tables["analysis_position"]) == len(tables["analysis_line"]) == 3
    assert len(tables["analysis_move"]) == len(tables["analysis_critical"]) == 1

    snapshot = backup.create("manual")
    with engine.begin() as connection:
        connection.execute(store.positions.update().values(fen="not the legal position"))
    invalid = backup.create("manual")
    with pytest.raises(BackupError, match="analysis evidence is invalid"):
        backup.prepare(backup.listed(invalid.id), initialize)
    assert store.delete_game(game.id)
    preview = backup.prepare(backup.listed(snapshot.id), initialize)
    backup.restore(preview.token, engine)
    assert backup.export(engine)["tables"] == document["tables"]
    assert {run.status for run in store.history(game.id)} == {"incomplete", "cancelled"}


def test_additive_upgrade_older_backup_and_downgrade_refusal(tmp_path: Path) -> None:
    path = tmp_path / "older.sqlite3"
    engine = create_database_engine(path)
    service = BackupService(path)
    try:
        migrate_database(engine, path, revision=PREVIOUS)
        profiles, _, planner, sessions = initialize(engine)
        profiles.create(Configuration.model_validate(SETUP))
        today = date.fromisoformat(DAY)
        planner.calendar_today = sessions.today = lambda: today
        saved = planner.save(TrainingPlan.model_validate(plan()))
        active = sessions.start(
            StartSession(mission_id=mission(saved.model_dump())["id"], day=today)
        )
        assert active.current_id is not None
        sessions.apply(
            active.id,
            ExerciseCommand(
                action="finish",
                exercise_id=active.current_id,
                revision=active.revision,
                record=ExerciseRecord(notes="Preserve the 0014 training record."),
            ),
        )
        games = GameStore(engine)
        game = sample_game(profile_id(engine))
        games.create(game)
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO engine_resource_settings(singleton,profile) VALUES (1,'eco')")
            )
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO engine_installation (id, origin, path, name, sha256, "
                    "validated_at, needs_validation) "
                    "VALUES (:id,'external','/stockfish','Stockfish',"
                    ":sha,0,0)"
                ),
                {"id": uuid4().hex, "sha": SHA},
            )
        before = service.export(engine)
        snapshot = service.create("manual")
        migrate_database(engine, path, before_upgrade=lambda: service.create("pre-update"))
        after = service.export(engine)
        old_tables, new_tables = before["tables"], after["tables"]
        assert isinstance(old_tables, dict) and isinstance(new_tables, dict)
        assert new_tables["exercise_execution"] == [
            row | {"guided_progress": None} for row in old_tables["exercise_execution"]
        ]
        for key in old_tables.keys() - {"alembic_version", "exercise_execution"}:
            assert old_tables[key] == new_tables[key]
        store = AnalysisStore(games)
        store.create_run(spec(game))
        config = migration_config()
        with pytest.raises(RuntimeError, match="analysis evidence"):
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                command.downgrade(config, PREVIOUS)
        preview = service.prepare(service.listed(snapshot.id), initialize)
        assert preview.manifest.schema_revision == PREVIOUS
        service.restore(preview.token, engine)
        assert games.get(game.id) == game
        assert store.history(game.id) == []
    finally:
        service.close()
        engine.dispose()


def test_processing_completion_does_not_claim_usable_evidence(
    database: tuple[Engine, AnalysisStore, Game],
    tmp_path: Path,
) -> None:
    engine, store, game = database
    run = store.create_run(spec(game))
    absent = [
        PositionDraft(
            position_index=index,
            configuration=CONFIG,
            requested_depth=16,
            purpose="standard",
            eligibility="incomplete",
            incomplete_reason="No scored line.",
        )
        for index in range(3)
    ]
    forced = position(0, "e2e4", root_move="e2e4")
    unrelated = position(0, "d2d4", depth=22)
    result = store.append(
        run.id,
        EvidenceBatch(
            positions=[*absent, forced, unrelated],
            moves=[move(1, *absent[:2], black=False)],
            lifecycle=Lifecycle(status="completed", completed_at_ms=200),
        ),
    )
    assert result.status == "completed"
    assert result.coverage.positions_recorded == 3
    assert result.coverage.positions_eligible == 0
    assert result.coverage.moves_recorded == 1
    assert result.coverage.eligibility == "unusable" and not result.coverage.comparable
    assert store.history(game.id)[0] == result
    snapshot = store.read(run.id)
    assert snapshot is not None and snapshot.run == result
    store.validate_snapshot()
    backup = BackupService(tmp_path / "analysis.sqlite3")
    saved = backup.create("manual")
    preview = backup.prepare(backup.listed(saved.id), initialize)
    backup.restore(preview.token, engine)
    assert store.history(game.id)[0].coverage.eligibility == "unusable"


def test_processing_can_finish_with_partially_eligible_unresolved_move(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, game = database
    run = store.create_run(spec(game))
    first = position(0, "e2e4")
    after = PositionDraft(
        position_index=1,
        configuration=CONFIG,
        requested_depth=16,
        purpose="standard",
        eligibility="incomplete",
        incomplete_reason="No scored line.",
    )
    result = store.append(
        run.id,
        EvidenceBatch(
            positions=[first, after],
            moves=[
                move(1, first, after, black=False).model_copy(
                    update={
                        "verification_status": "unresolved",
                        "unresolved_reason": "No paired score.",
                    }
                )
            ],
            lifecycle=Lifecycle(status="completed", completed_at_ms=201),
        ),
    )
    assert result.coverage.positions_eligible == 1 and result.coverage.moves_eligible == 0
    assert result.coverage.eligibility == "partial" and not result.coverage.comparable
    snapshot = store.read(run.id)
    assert snapshot is not None and snapshot.moves[0].verification_status == "unresolved"


def test_multipv_counts_distinct_lines_up_to_legal_and_constrained_root_limits(
    database: tuple[Engine, AnalysisStore, Game],
) -> None:
    _, store, game = database
    run = store.create_run(spec(game))
    root = position(0, "e2e4").model_copy(update={"multipv": 3})
    duplicate = root.model_copy(
        update={
            "lines": [
                root.lines[0],
                root.lines[0].model_copy(update={"rank": 2}),
                root.lines[0].model_copy(update={"rank": 3, "pv": ["d2d4"]}),
            ],
        }
    )
    for draft in (root, duplicate):
        with pytest.raises(AnalysisError, match="expected distinct"):
            store.append(run.id, EvidenceBatch(positions=[draft]))
    partial = root.model_copy(
        update={"eligibility": "incomplete", "incomplete_reason": "Partial PV."}
    )
    constrained = position(0, "e2e4", root_move="e2e4").model_copy(update={"multipv": 3})
    store.append(run.id, EvidenceBatch(positions=[partial, constrained]))
    found = store.read(run.id)
    assert found is not None
    assert {p.eligibility for p in found.positions} == {"eligible", "incomplete"}
    single = Game(
        profile_id=game.profile_id,
        user_color="black",
        primary_source=local_source(),
        initial_fen="k7/8/K7/8/8/8/8/Q7 b - - 0 1",
    )
    store.games.create(single)
    single_run = store.create_run(spec(single))
    store.append(
        single_run.id,
        EvidenceBatch(positions=[position(0, "a8b8").model_copy(update={"multipv": 5})]),
    )
    store.validate_snapshot()


@pytest.mark.parametrize("mismatch", ["depth", "time", "nodes", "threads", "hash", "option"])
def test_adjacent_reported_changes_require_matching_search_inputs(
    database: tuple[Engine, AnalysisStore, Game],
    mismatch: str,
) -> None:
    _, store, game = database
    run = store.create_run(spec(game))
    a, b = position(0, "e2e4"), position(1, "e7e5")
    updates: dict[str, dict[str, object]] = {
        "depth": {"requested_depth": 18, "attained_depth": 18},
        "time": {"time_ms": 1000},
        "nodes": {"node_limit": 50_000},
        "threads": {"configuration": CONFIG.model_copy(update={"threads": 4})},
        "hash": {"configuration": CONFIG.model_copy(update={"hash_mib": 512})},
        "option": {"configuration": CONFIG.model_copy(update={"options": {"SyzygyProbeDepth": 2}})},
    }
    b = b.model_copy(update=updates[mismatch])
    measured = move(1, a, b, black=False).model_copy(update={"cp_loss": 0, "expected_change": 0.0})
    with pytest.raises(AnalysisError, match="compatible eligible adjacent"):
        store.append(run.id, EvidenceBatch(positions=[a, b], moves=[measured]))
    assert store.read(run.id) is not None
    store.append(run.id, EvidenceBatch(positions=[a, b], moves=[move(1, a, b, black=False)]))
    snapshot = store.read(run.id)
    assert snapshot is not None and snapshot.run.coverage.moves_eligible == 0


@pytest.mark.parametrize(
    "bad_reference",
    [
        "other_run",
        "wrong_position",
        "forced",
        "depth",
        "config",
        "ineligible",
        "wrong_played_move",
        "missing",
    ],
)
def test_same_root_verification_requires_a_compatible_explicit_pair(
    database: tuple[Engine, AnalysisStore, Game],
    bad_reference: str,
) -> None:
    _, store, game = database
    run = store.create_run(spec(game))
    a, b = position(0, "e2e4"), position(1, "e7e5")
    store.append(run.id, EvidenceBatch(positions=[a, b], moves=[move(1, a, b, black=False)]))
    reference = position(0, "d2d4", depth=22)
    forced = position(0, "e2e4", depth=22, root_move="e2e4")
    writes = [forced]
    if bad_reference == "other_run":
        store.append(store.create_run(spec(game)).id, EvidenceBatch(positions=[reference]))
    elif bad_reference == "missing":
        pass
    elif bad_reference == "forced":
        reference = forced
    else:
        if bad_reference == "wrong_position":
            reference = position(1, "e7e5", depth=22)
        elif bad_reference == "depth":
            reference = position(0, "d2d4", depth=20)
        elif bad_reference == "config":
            reference = reference.model_copy(
                update={
                    "configuration": CONFIG.model_copy(update={"hash_mib": 128}),
                }
            )
        elif bad_reference == "ineligible":
            reference = reference.model_copy(
                update={
                    "eligibility": "ineligible",
                    "incomplete_reason": "Bounded recheck.",
                }
            )
        elif bad_reference == "wrong_played_move":
            forced = position(0, "d2d4", depth=22, root_move="d2d4")
            writes = [forced]
        writes.append(reference)
    decision = MoveVerification(
        ply=1,
        verification_id=forced.id,
        verification_status="verified",
        verification_reference_id=None if bad_reference == "missing" else reference.id,
    )
    with pytest.raises((AnalysisError, ValidationError)):
        store.append(run.id, EvidenceBatch(positions=writes, verifications=[decision]))
    found = store.read(run.id)
    assert found is not None and len(found.positions) == 2
    assert found.moves[0].verification_status == "pending"


@pytest.mark.parametrize("tamper", ["short_multipv", "adjacent", "same_root", "critical"])
def test_staged_restore_rejects_semantically_invalid_comparisons(
    database: tuple[Engine, AnalysisStore, Game],
    tmp_path: Path,
    tamper: str,
) -> None:
    engine, store, game = database
    run = store.create_run(spec(game))
    a, b = position(0, "e2e4"), position(1, "e7e5")
    wide = position(0, "e2e4").model_copy(
        update={
            "multipv": 2,
            "lines": [
                a.lines[0],
                a.lines[0].model_copy(
                    update={
                        "rank": 2,
                        "pv": ["d2d4"],
                    }
                ),
            ],
        }
    )
    reference = position(0, "d2d4", depth=22)
    forced = position(0, "e2e4", depth=22, root_move="e2e4")
    wrong = position(0, "d2d4", depth=20)
    record = move(1, a, b, black=False).model_copy(
        update={
            "expected_loss": 0.0,
            "verification_id": forced.id,
            "verification_reference_id": reference.id,
            "verification_status": "verified",
        }
    )
    flag = CriticalEvidence(
        position_index=0,
        position_id=a.id,
        move_ply=1,
        flag="significant",
        flag_version="v1",
        provenance="fixture",
        verification_reference_id=reference.id,
        verification_id=forced.id,
        verification_status="verified",
    )
    store.append(
        run.id,
        EvidenceBatch(
            positions=[a, b, wide, reference, forced, wrong],
            moves=[record],
            critical=[flag],
        ),
    )
    backup = BackupService(tmp_path / "analysis.sqlite3")
    snapshot = backup.create("manual")
    preview = backup.prepare(backup.listed(snapshot.id), initialize)
    backup.close()
    assert preview.manifest.schema_revision == REVISION
    with engine.begin() as connection:
        if tamper == "short_multipv":
            connection.execute(
                store.lines.delete().where(
                    store.lines.c.position_id == wide.id,
                    store.lines.c.rank == 2,
                )
            )
        elif tamper == "adjacent":
            connection.execute(store.moves.update().values(before_id=wrong.id))
        elif tamper == "same_root":
            connection.execute(store.moves.update().values(verification_reference_id=wrong.id))
        else:
            connection.execute(store.critical.update().values(verification_reference_id=wrong.id))
    snapshot = backup.create("manual")
    with pytest.raises(BackupError, match="analysis evidence is invalid"):
        backup.prepare(backup.listed(snapshot.id), initialize)


def test_migrate_and_restore_0015_preserving_legacy_claims(tmp_path: Path) -> None:
    path = tmp_path / "legacy.sqlite3"
    engine = create_database_engine(path)
    backup = BackupService(path)
    try:
        migrate_database(engine, path, revision="0015_analysis_data")
        add_profile(engine)
        initialize(engine)
        game = sample_game(profile_id(engine))
        GameStore(engine).create(game)
        assert game.initial_fen is not None
        run = AnalysisRun(
            **spec(game).model_dump(),
            game_fingerprint=content_key(game.initial_fen, game.moves),
        )
        a, b, c = position(0, "e2e4"), position(1, "e7e5"), position(2, "g1f3")
        a = a.model_copy(
            update={
                "multipv": 2,
                "lines": [
                    a.lines[0],
                    a.lines[0].model_copy(
                        update={
                            "rank": 2,
                            "pv": ["d2d4"],
                        }
                    ),
                ],
            }
        )
        constrained = position(0, "e2e4", root_move="e2e4", depth=22)
        unmatched = position(0, "d2d4", depth=22, root_move="d2d4")
        source = source_boards(game)
        with engine.begin() as connection:
            metadata = sa.MetaData()

            def insert(table: str, values: dict[str, object]) -> None:
                reflected = sa.Table(table, metadata, autoload_with=connection, resolve_fks=False)
                connection.execute(
                    reflected.insert().values(
                        **{
                            key: value.hex if isinstance(value, UUID) else value
                            for key, value in values.items()
                            if key in reflected.c
                        }
                    )
                )

            insert("analysis_run", run.model_dump())
            for draft in (a, b, c, constrained, unmatched):
                record = position_record(run, game, source, draft)
                insert("analysis_position", record.model_dump(exclude={"lines"}))
                # The older repository accepted one exact line for a requested MultiPV 2.
                insert("analysis_line", record.lines[0].model_dump() | {"position_id": record.id})
            evidence = move(1, a, b, black=False).model_copy(
                update={
                    "verification_status": "verified",
                    "verified_classification": "good",
                    "verification_id": constrained.id,
                    "preliminary_classification": "mistake",
                    "expected_loss": 0.0,
                    "cp_change": 0,
                }
            )
            insert("analysis_move", evidence.model_dump() | {"game_id": game.id, "run_id": run.id})
            valid = move(2, b, c, black=True).model_copy(update={"expected_loss": 0.0})
            insert("analysis_move", valid.model_dump() | {"game_id": game.id, "run_id": run.id})
            insert(
                "analysis_critical",
                {
                    "id": uuid4(),
                    "run_id": run.id,
                    "position_index": 0,
                    "position_id": a.id,
                    "move_ply": 1,
                    "flag": "significant",
                    "flag_version": "v1",
                    "provenance": "fixture",
                    "verification_id": unmatched.id,
                    "verification_status": "rejected",
                    "reason": "Legacy decision.",
                },
            )
        original = backup.create("manual")
        assert original.schema_revision == "0015_analysis_data"
        migrate_database(engine, path, before_upgrade=lambda: backup.create("pre-update"))
        store = AnalysisStore(GameStore(engine))
        upgraded = store.read(run.id)
        assert upgraded is not None
        partial = next(p for p in upgraded.positions if p.id == a.id)
        assert partial.eligibility == "incomplete" and len(partial.lines) == 1
        migrated = upgraded.moves[0]
        assert migrated.verification_status == "unresolved"
        assert migrated.preliminary_classification == "mistake"
        assert migrated.verification_id == constrained.id
        assert migrated.verified_classification is None and migrated.expected_loss is None
        assert migrated.legacy_claims is not None
        assert migrated.legacy_claims["verified_classification"] == "good"
        assert migrated.legacy_claims["expected_loss"] == 0.0
        assert upgraded.moves[1].expected_loss == 0.0
        assert upgraded.moves[1].legacy_claims is None
        assert upgraded.critical[0].verification_status == "unresolved"
        assert upgraded.critical[0].verification_id is None
        assert upgraded.critical[0].legacy_claims is not None
        assert upgraded.critical[0].legacy_claims["verification_id"] == unmatched.id.hex
        preview = backup.prepare(backup.listed(original.id), initialize)
        backup.restore(preview.token, engine)
        assert store.read(run.id) == upgraded
        assert backup.export(engine)["schema_revision"] == REVISION
    finally:
        backup.close()
        engine.dispose()
