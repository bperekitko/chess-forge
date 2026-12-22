import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from backup_helpers import pre_update_snapshot
from pydantic import ValidationError
from sqlalchemy import Connection, Engine, event, text
from sqlalchemy.exc import IntegrityError
from test_planner import DAY, SETUP, mission, plan

from backend.app import create_app, initialize
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database, migration_config
from backend.modules.backup.service import BackupService
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import GameStore
from backend.modules.planner.models import TrainingPlan
from backend.modules.profile.schema import Configuration
from backend.modules.session.models import ExerciseCommand, ExerciseRecord, StartSession

HEAD_REVISION = "0027_guided_training"
PREVIOUS_REVISION = "0009_bonus_sessions"
INITIAL_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
PGN = '[White "Test Player"]\r\n[Black "?"]\r\n\r\n1. e4 {[%clk 0:15:00]} e5 *\r\n'


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def sample_game(profile_id: UUID) -> Game:
    return Game(
        profile_id=profile_id,
        user_color="white",
        white_name="Test Player",
        played_on=date(2026, 12, 1),
        initial_fen=INITIAL_FEN,
        primary_source=GameSource(
            provider="chess_com",
            external_id="live:123",
            source_url="https://www.chess.com/game/live/123",
            source_account="test-player",
            original_pgn=PGN,
            source_metadata={"white": {"username": "test-player"}, "time_control": "900+10"},
            recorded_at_ms=1,
        ),
        moves=(
            Move(
                ply=1,
                san="e4",
                uci="e2e4",
                fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
                clock_remaining_ms=900_000,
            ),
            Move(ply=2, san="e5", uci="e7e5"),
        ),
    )


def local_source() -> GameSource:
    return GameSource(
        provider="pgn",
        pgn_filename="games.pgn",
        pgn_game_number=2,
        original_pgn=PGN.replace("\r\n", "\n"),
        recorded_at_ms=2,
    )


def profile_id(engine: Engine) -> UUID:
    with engine.connect() as connection:
        return UUID(connection.execute(text("SELECT id FROM user_profile")).scalar_one())


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    database = tmp_path / "db"
    db_engine = create_database_engine(database)
    migrate_database(db_engine, database)
    try:
        with db_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO user_profile (id, slot, display_name) VALUES (:id, 1, 'Player')"),
                {"id": uuid4().hex},
            )
        yield db_engine
    finally:
        db_engine.dispose()


def test_game_round_trip_multiple_sources_and_candidate_lookup(engine: Engine) -> None:
    store = GameStore(engine)
    original = sample_game(profile_id(engine))
    store.create(original)
    local = local_source()
    store.add_source(original.id, local)
    assert store.find_by_source("chess_com", "live:123") == original.id
    assert store.find_by_source("lichess", "live:123") is None
    assert store.find_content_candidates(original.profile_id, INITIAL_FEN, original.moves) == [
        original.id
    ]

    lichess = GameSource(provider="lichess", external_id="ab123456", original_pgn=PGN)
    replay = original.model_copy(update={"id": uuid4(), "primary_source": lichess})
    store.create(replay)
    assert set(store.find_content_candidates(original.profile_id, INITIAL_FEN, original.moves)) == {
        original.id,
        replay.id,
    }

    assert store.set_notes(original.id, "Review the opening.")
    assert store.set_diagnostic_inclusion(original.id, included=False)
    assert GameStore(engine).get(original.id) == original.model_copy(
        update={
            "notes": "Review the opening.",
            "included_in_diagnostics": False,
            "additional_sources": (local,),
        }
    )
    assert store.delete(original.id)
    assert not store.delete(original.id)
    assert store.get(original.id) is None
    assert store.find_by_source("chess_com", "live:123") is None
    assert store.get(replay.id) == replay
    with engine.connect() as connection:
        for table in (store.moves, store.sources):
            assert not connection.execute(
                table.select().where(table.c.game_id == original.id)
            ).all()


def test_game_read_keeps_one_snapshot_during_concurrent_delete(engine: Engine) -> None:
    store = GameStore(engine)
    original = sample_game(profile_id(engine)).model_copy(
        update={"additional_sources": (local_source(),)}
    )
    store.create(original)
    deleted = False

    def delete_before_moves(
        connection: Connection, _cursor: object, statement: str, *_: object
    ) -> None:
        nonlocal deleted
        if "FROM game_move " in statement:
            reader = connection.connection.driver_connection
            assert isinstance(reader, sqlite3.Connection) and reader.in_transaction
            # The parent SELECT already ran. Commit the cascading delete on another connection.
            deleted = store.delete(original.id)

    event.listen(engine, "before_cursor_execute", delete_before_moves)
    try:
        read = store.get(original.id)
    finally:
        event.remove(engine, "before_cursor_execute", delete_before_moves)

    assert deleted
    assert read == original
    assert store.get(original.id) is None


def test_duplicate_source_claim_rolls_back_under_concurrent_writes(engine: Engine) -> None:
    store = GameStore(engine)
    game = sample_game(profile_id(engine))
    second_source = game.primary_source.model_copy(update={"id": uuid4()})
    other = game.model_copy(update={"id": uuid4(), "primary_source": second_source})

    def save(candidate: Game) -> UUID | None:
        try:
            store.create(candidate)
        except IntegrityError:
            return None
        return candidate.id

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, (game, other)))
    (winner,) = (result for result in results if result is not None)
    assert store.find_by_source("chess_com", "live:123") == winner
    assert store.find_content_candidates(game.profile_id, INITIAL_FEN, game.moves) == [winner]


def test_sqlite_rejects_broken_game_relationships_and_values(engine: Engine) -> None:
    store = GameStore(engine)
    game = sample_game(profile_id(engine))
    store.create(game)

    for statement in (
        "UPDATE game SET variant = 'chess960'",
        "UPDATE game SET played_on = '2026-02-31'",
        "UPDATE game SET included_in_diagnostics = 2",
        "UPDATE game SET white_rating = 1301.5",
        "UPDATE game SET primary_source_id = 'missing'",
        "UPDATE game SET profile_id = 'missing'",
        "UPDATE game_source SET external_id = NULL",
        "UPDATE game_source SET original_pgn = ' '",
        "UPDATE game_source SET source_metadata = '[]'",
        "UPDATE game_source SET source_metadata = 'invalid JSON'",
        "UPDATE game_move SET clock_remaining_ms = -1",
        "UPDATE game_move SET uci = 'a1a1'",
        "DELETE FROM game_move WHERE ply = 1",
        "DELETE FROM game_source",
    ):
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(text(statement))
    other = game.model_copy(update={"id": uuid4(), "primary_source": local_source()})
    store.create(other)
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            store.games.update()
            .where(store.games.c.id == game.id)
            .values(primary_source_id=other.primary_source.id)
        )
    assert store.get(game.id) == game
    with pytest.raises(ValidationError, match="continuous main line"):
        Game.model_validate(game.model_dump() | {"moves": (game.moves[1],)})


def test_downgrade_protects_saved_games(engine: Engine) -> None:
    store = GameStore(engine)
    original = sample_game(profile_id(engine)).model_copy(update={"primary_source": local_source()})
    store.create(original)
    config = migration_config()
    with pytest.raises(RuntimeError, match="saved games"), engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, PREVIOUS_REVISION)
    assert store.get(original.id) == original

    assert store.delete(original.id)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, PREVIOUS_REVISION)
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            PREVIOUS_REVISION
        )
        assert (
            connection.scalar(
                text(
                    "SELECT COUNT(*) FROM sqlite_schema "
                    "WHERE name IN ('game', 'game_move', 'game_source')"
                )
            )
            == 0
        )


def test_game_backup_restore_and_full_export(engine: Engine, tmp_path: Path) -> None:
    store = GameStore(engine)
    service = BackupService(tmp_path / "db")
    game = sample_game(profile_id(engine)).model_copy(
        update={"included_in_diagnostics": False, "additional_sources": (local_source(),)}
    )
    store.create(game)
    document = service.export(engine)
    assert document["schema_revision"] == HEAD_REVISION
    tables = document["tables"]
    assert isinstance(tables, dict)
    (saved_game,) = tables["game"]
    assert saved_game["id"] == game.id.hex and saved_game["result"] is None
    assert saved_game["black_rating"] is None and saved_game["rated"] is None
    assert saved_game["included_in_diagnostics"] is False
    sources = {source["provider"]: source for source in tables["game_source"]}
    assert sources["chess_com"]["original_pgn"] == PGN
    assert sources["chess_com"]["source_metadata"] == game.primary_source.source_metadata
    assert sources["pgn"]["pgn_game_number"] == 2
    assert all(source["game_id"] == game.id.hex for source in sources.values())
    moves = sorted(tables["game_move"], key=lambda move: move["ply"])
    assert [move["uci"] for move in moves] == ["e2e4", "e7e5"]
    assert [move["clock_remaining_ms"] for move in moves] == [900_000, None]

    snapshot = service.create("manual")
    assert snapshot.schema_revision == HEAD_REVISION
    assert store.delete(game.id)
    staged = service.prepare(service.listed(snapshot.id), initialize)
    service.restore(staged.token, engine)
    assert GameStore(engine).get(game.id) == game


@pytest.mark.anyio
async def test_v010_training_data_survives_upgrade_and_older_backup_restore(tmp_path: Path) -> None:
    database = tmp_path / "db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database, revision=PREVIOUS_REVISION)
        profiles, _, planner, sessions = initialize(engine)
        profiles.create(Configuration.model_validate(SETUP))
        today = date.fromisoformat(DAY)
        planner.calendar_today = sessions.today = lambda: today
        saved = planner.save(TrainingPlan.model_validate(plan()))
        scheduled = mission(saved.model_dump())
        session = sessions.start(StartSession(mission_id=scheduled["id"], day=today))
        assert session.current_id is not None
        sessions.apply(
            session.id,
            ExerciseCommand(
                action="finish",
                exercise_id=session.current_id,
                revision=session.revision,
                record=ExerciseRecord(notes="Preserve this record."),
            ),
        )

        backups = BackupService(database)
        before = backups.export(engine)
        snapshot = backups.create("manual")
        assert snapshot.schema_revision == PREVIOUS_REVISION

        app = create_app(database)
        async with app.router.lifespan_context(app):
            current = backups.export(engine)
            assert current["schema_revision"] == HEAD_REVISION
            before_tables = before["tables"]
            assert isinstance(before_tables, dict)
            assert current["tables"] == before_tables | {
                "exercise_execution": [
                    row | {"guided_progress": None} for row in before_tables["exercise_execution"]
                ],
                "engine_installation": [],
                "engine_selection": [],
                "engine_resource_settings": [],
                "engine_benchmark": [],
                "analysis_run": [],
                "analysis_position": [],
                "analysis_line": [],
                "analysis_move": [],
                "analysis_critical": [],
                "analysis_job": [],
                "analysis_queue_control": [{"id": 1, "paused": False}],
                "analytics_revision": [{"game_id": "", "revision": 0}],
                "training_hypothesis": [],
                "hypothesis_revision": [],
                "hypothesis_evidence": [],
                "hypothesis_revision_evidence": [],
                "hypothesis_alternative": [],
                "diagnostic_validation": [],
                "training_intervention": [],
                "weakness_refresh": [],
                "training_priority_proposal": [],
                "active_training_priority": [],
                "game": [],
                "game_source": [],
                "chess_com_account": [],
                "chess_com_archive": [],
                "chess_com_review": [],
                "chess_com_suppression": [],
                "lichess_account": [],
                "lichess_review": [],
                "lichess_suppression": [],
                "game_move": [],
            }
            pre_update = pre_update_snapshot(tmp_path)
            with closing(sqlite3.connect(pre_update)) as connection:
                assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                    PREVIOUS_REVISION,
                )
                assert connection.execute("SELECT COUNT(*) FROM training_session").fetchone() == (
                    1,
                )

            staged = backups.prepare(backups.location / snapshot.filename, initialize)
            assert staged.manifest.schema_revision == PREVIOUS_REVISION
            backups.restore(staged.token, engine)
            assert backups.export(engine)["tables"] == current["tables"]
    finally:
        engine.dispose()
