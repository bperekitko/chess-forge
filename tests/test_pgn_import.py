import base64
import hashlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError
from test_configuration import HEADERS, payload, run_app
from test_planner import DAY, mission, plan

from backend.app import initialize
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.backup.service import BackupService
from backend.modules.games.models import Color, Game
from backend.modules.games.pgn import MAX_FILE_BYTES, Encoding
from backend.modules.games.pgn_import import (
    Choice,
    Confirmation,
    GameResult,
    ImportConflict,
    InputError,
    PGNImport,
    Preview,
    PreviewRequest,
    Upload,
)
from backend.modules.games.store import GameStore
from backend.modules.planner.models import TrainingPlan
from backend.modules.profile.schema import Configuration
from backend.modules.session.models import ExerciseCommand, ExerciseRecord, StartSession

API = "/api/games/imports/pgn"


def pgn(
    moves: str = "1. e4 e5 2. Nf3 1-0",
    *,
    white: str = "Test Player",
    black: str = "Opponent",
    day: str = "2026.11.20",
    result: str = "1-0",
    headers: str = "",
) -> str:
    return (
        f'[Event "Local club"]\n[White "{white}"]\n[Black "{black}"]\n'
        f'[Date "{day}"]\n[Result "{result}"]\n{headers}\n{moves}\n'
    )


def upload(source: str | bytes, name: str = "games.pgn", encoding: Encoding = "utf-8") -> Upload:
    data = source.encode(encoding) if isinstance(source, str) else source
    return Upload(name=name, content_base64=base64.b64encode(data).decode(), encoding=encoding)


def build(importer: PGNImport, *files: Upload) -> Preview:
    return importer.preview(PreviewRequest(files=list(files)))


def confirm_game(entry: GameResult, color: Color = "white") -> Confirmation:
    return Confirmation(decisions={entry.entry_id: Choice(action="create", color=color)})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def importer(tmp_path: Path) -> Iterator[PGNImport]:
    database = tmp_path / "library.db"
    engine = create_database_engine(database)
    try:
        migrate_database(engine, database)
        profiles, _, _, _ = initialize(engine)
        configuration = payload()
        configuration["profile"] = {
            "display_name": "Test Player",
            "chess_com_username": "player_42",
        }
        profiles.create(Configuration.model_validate(configuration))
        yield PGNImport(GameStore(engine), profiles)
    finally:
        engine.dispose()


def test_preserves_pgn_and_normalizes_move_metadata_and_clocks(importer: PGNImport) -> None:
    annotations = (
        "1.e4! $1 { [%clk 0:05:01.2] [%emt 1:02.03] } "
        "e5 (1... c5 { [%clk 0:05:00] } (1... e6) 2. Nf3) "
        "2. Nf3 ; preserved line comment\nNc6 {[%clk 00:00]} 1-0"
    )
    original = pgn(
        annotations,
        headers=(
            '[WhiteElo "1560"]\n[BlackElo "?"]\n[UTCDate "2026.11.20"]\n'
            '[UTCTime "08:00:28"]\n[TimeControl "300+5"]\n[ECO "c44"]\n'
            '[Termination "resignation"]\n[Opening "King Pawn"]\n'
        ),
    ).replace("\n", "\r\n")
    data = b"\xef\xbb\xbf" + original.encode()
    preview = build(importer, upload(data, r"C:\fakepath\Board.pgn"))
    (row,) = preview.files[0].games
    assert row.suggested_color == "white" and row.ply_count == 4
    assert importer.store.get(row.entry_id) is None
    outcome = importer.confirm(preview.token, confirm_game(row))
    assert outcome.counts["created"] == 1
    game = importer.store.get(row.entry_id)
    assert game is not None
    assert game.primary_source.original_pgn == original
    assert game.primary_source.pgn_filename == "Board.pgn"
    assert game.primary_source.external_id == f"sha256:{hashlib.sha256(data).hexdigest()}:1"
    assert game.primary_source.source_metadata == {
        "tags": {
            "Event": "Local club",
            "White": "Test Player",
            "Black": "Opponent",
            "Date": "2026.11.20",
            "Result": "1-0",
            "WhiteElo": "1560",
            "BlackElo": "?",
            "UTCDate": "2026.11.20",
            "UTCTime": "08:00:28",
            "TimeControl": "300+5",
            "ECO": "c44",
            "Termination": "resignation",
            "Opening": "King Pawn",
        }
    }
    assert game.played_on == date(2026, 11, 20)
    assert game.started_at_ms == int(
        datetime(2026, 11, 20, 8, 0, 28, tzinfo=UTC).timestamp() * 1000
    )
    assert game.white_rating == 1560 and game.black_rating is None
    assert game.eco == "C44" and game.result == "1-0" and game.termination == "resignation"
    assert game.rated is None and game.ended_at_ms is None and game.time_class is None
    assert (game.initial_clock_ms, game.increment_ms) == (300_000, 5_000)
    assert [move.san for move in game.moves] == ["e4", "e5", "Nf3", "Nc6"]
    assert [move.uci for move in game.moves] == ["e2e4", "e7e5", "g1f3", "b8c6"]
    assert [move.clock_remaining_ms for move in game.moves] == [301_200, None, None, 0]
    assert [move.elapsed_ms for move in game.moves] == [62_030, None, None, None]
    assert game.moves[0].fen_after == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


@pytest.mark.parametrize(
    ("encoding", "white"),
    [("utf-8", "Łukasz"), ("windows-1252", "René — Test"), ("iso-8859-1", "André")],
)
def test_supported_encodings(importer: PGNImport, encoding: Encoding, white: str) -> None:
    source = pgn(white=white)
    preview = build(importer, upload(source, encoding=encoding))
    row = preview.files[0].games[0]
    assert row.white == white
    assert importer.confirm(preview.token, confirm_game(row)).counts["created"] == 1
    saved = importer.store.get(row.entry_id)
    assert saved is not None and saved.primary_source.original_pgn == source


@pytest.mark.parametrize(
    ("fen", "moves", "first_uci", "first_san", "color"),
    [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "1. 0-0 O-O-O", "e1g1", "O-O", "white"),
        ("7k/P7/8/8/8/8/8/7K w - - 0 1", "1. a8Q+", "a7a8q", "a8=Q+", "white"),
        ("7k/8/8/3pP3/8/8/8/7K w - d6 0 21", "21. exd6", "e5d6", "exd6", "white"),
        ("7k/8/8/8/8/8/7p/K7 b - - 0 23", "23... h1=Q+", "h2h1q", "h1=Q+", "black"),
    ],
)
def test_standard_chess_from_a_custom_position(
    importer: PGNImport, fen: str, moves: str, first_uci: str, first_san: str, color: Color
) -> None:
    text = pgn(moves + " *", result="*", headers=f'[SetUp "1"]\n[FEN "{fen}"]\n')
    preview = build(importer, upload(text))
    (entry,) = preview.files[0].games
    assert entry.status == "new", entry.errors
    importer.confirm(preview.token, confirm_game(entry, color))
    saved = importer.store.get(entry.entry_id)
    assert saved is not None and saved.initial_fen == fen and saved.result is None
    assert saved.user_color == color
    assert (saved.moves[0].san, saved.moves[0].uci) == (first_san, first_uci)
    assert saved.moves[0].fen_after is not None


@pytest.mark.parametrize(
    ("body", "headers", "error"),
    [
        ("1. e4 e5 2. Bz9 1-0", "", "Invalid SAN"),
        ("1. e4 e5 2. Nxf3 1-0", "", "Illegal or inconsistent"),
        ("1. e4+ 1-0", "", "Illegal or inconsistent"),
        ("1. e4 e5", "", "termination marker"),
        ("1. e4 1-0 ignored", "", "after the game termination"),
        ("1. e4 0-1", "", "disagrees"),
        ("1. e4 1-0", '[Variant "Chess960"]\n', "Unsupported variant"),
        ("1. e4 1-0", '[SetUp "1"]\n', "SetUp and FEN"),
        ("1. e4 1-0", '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n', "valid standard"),
        ("1. e4 (1. e3 (1. Qh5)) e5 1-0", "", "Illegal or inconsistent"),
        ("1. e4 (1. d4 e5 1-0", "", "Unexpected PGN token"),
        ('1. e4 {"unclosed comment" 1-0', "", "Unexpected PGN token"),
        ("1. e4 1-0", '[PlyCount "4"]\n', "PlyCount"),
        ("1. -- 1-0", "", "Invalid SAN"),
    ],
)
def test_malformed_and_nonstandard_records_are_skipped(
    importer: PGNImport, body: str, headers: str, error: str
) -> None:
    preview = build(importer, upload(pgn(body, headers=headers)))
    (row,) = preview.files[0].games
    assert row.status == "error" and error in row.errors[0]
    assert importer.confirm(preview.token, Confirmation(decisions={})).counts["error"] == 1


@pytest.mark.parametrize(
    ("moves", "fen", "declared", "expected", "reason"),
    [
        ("1. f3 e5 2. g4 Qh4#", None, "1-0", "0-1", "checkmate"),
        ("1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7#", None, "*", "1-0", "checkmate"),
        ("1. Qg6", "7k/5K2/8/6Q1/8/8/8/8 w - - 0 1", "0-1", "1/2-1/2", "stalemate"),
        ("76. Ra2", "7k/8/8/8/8/8/8/R3K3 w - - 149 76", "1-0", "1/2-1/2", "seventyfive moves"),
        ("1. Kxd2", "7k/8/8/8/8/8/3r4/4K3 w - - 0 1", "1-0", "1/2-1/2", "insufficient material"),
        (
            "1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 "
            "5. Nf3 Nf6 6. Ng1 Ng8 7. Nf3 Nf6 8. Ng1 Ng8",
            None,
            "0-1",
            "1/2-1/2",
            "fivefold repetition",
        ),
    ],
)
def test_terminal_board_requires_the_matching_result(
    importer: PGNImport, moves: str, fen: str | None, declared: str, expected: str, reason: str
) -> None:
    headers = f'[SetUp "1"]\n[FEN "{fen}"]\n' if fen is not None else ""
    bad = pgn(f"{moves} {declared}", headers=headers, result=declared)
    good = pgn(f"{moves} {expected}", headers=headers, result=expected)
    preview = build(importer, upload(bad + "\n" + good))
    invalid, valid = preview.files[0].games
    assert invalid.status == "error" and reason in invalid.errors[0]
    assert valid.status == "new" and valid.result == expected
    receipt = importer.confirm(preview.token, confirm_game(valid))
    assert receipt.counts["error"] == receipt.counts["created"] == 1
    saved = importer.store.get(valid.entry_id)
    assert saved is not None and saved.result == expected


@pytest.mark.parametrize(
    ("moves", "fen", "result", "termination"),
    [
        ("1. f3 e5 2. g4 Nc6 (2... Qh4#)", None, "0-1", "resignation"),
        ("1. e4 e5", None, "1-0", "time forfeit"),
        ("1. e4 e5", None, "1/2-1/2", "draw agreed"),
        ("51. Ra2", "7k/8/8/8/8/8/8/R3K3 w - - 99 51", "1-0", "resignation"),
    ],
)
def test_non_terminal_game_keeps_its_reported_result(
    importer: PGNImport, moves: str, fen: str | None, result: str, termination: str
) -> None:
    headers = f'[Termination "{termination}"]\n'
    if fen is not None:
        headers += f'[SetUp "1"]\n[FEN "{fen}"]\n'
    preview = build(importer, upload(pgn(f"{moves} {result}", result=result, headers=headers)))
    (entry,) = preview.files[0].games
    assert entry.status == "new" and entry.result == result
    importer.confirm(preview.token, confirm_game(entry))
    saved = importer.store.get(entry.entry_id)
    assert saved is not None and saved.result == result and saved.termination == termination


def test_partial_multifile_import_and_player_confirmation(importer: PGNImport) -> None:
    good = pgn(black="PLAYER_42", white="Opponent")
    bad = pgn("1. e8 1-0", day="2026.11.21")
    ambiguous_player = pgn(black="player_42", white="test player", day="2026.11.22")
    preview = build(
        importer,
        upload(good + "\n" + bad + "\n" + ambiguous_player),
        upload(b"\xff", "bad-encoding.pgn"),
        upload("1. d4 *\n\n1. c4 *", "no-tags.pgn"),
    )
    first, broken, plain = preview.files
    assert [g.ordinal for g in first.games] == [1, 2, 3]
    assert [g.status for g in first.games] == ["new", "error", "new"]
    assert first.games[0].suggested_color == "black"
    assert first.games[2].suggested_color is None
    assert broken.file_error and not broken.games
    assert [g.status for g in plain.games] == ["new", "new"]
    receipt = importer.confirm(
        preview.token,
        Confirmation(
            decisions={
                first.games[0].entry_id: Choice(action="create", color="black"),
                first.games[2].entry_id: Choice(action="create", color="white"),
                plain.games[0].entry_id: Choice(action="create", color="white"),
            }
        ),
    )
    assert receipt.counts["created"] == 3 and receipt.counts["skipped"] == 1
    assert receipt.counts["error"] == 1 and receipt.file_errors == 1
    assert importer.store.get(plain.games[1].entry_id) is None


def test_corrupt_header_does_not_import_part_of_the_same_game(importer: PGNImport) -> None:
    damaged = pgn().replace('[White "Test Player"]', '[White "Test Player]')
    intact = pgn(day="2026.11.21")
    preview = build(importer, upload(damaged + "\n" + intact))
    bad, good = preview.files[0].games
    assert bad.status == "error"
    assert good.status == "new" and good.ordinal == 2
    importer.confirm(preview.token, confirm_game(good))
    saved = importer.store.get(good.entry_id)
    assert saved is not None and saved.primary_source.original_pgn == intact


def test_unavailable_optional_values_and_conflicting_clocks(importer: PGNImport) -> None:
    source = pgn(
        "1. d4 {[%clk 0:15:00] [%clk 0:14:59]} d5 {[%emt seconds]} 1-0",
        white="?",
        black="?",
        day="2026.??.??",
        headers='[WhiteElo "?"]\n[TimeControl "40/900"]\n',
    )
    preview = build(importer, upload(source))
    (entry,) = preview.files[0].games
    assert entry.status == "new" and len(entry.warnings) == 2
    importer.confirm(preview.token, confirm_game(entry))
    game = importer.store.get(entry.entry_id)
    assert game is not None
    assert game.played_on is None and game.white_name is None and game.black_name is None
    assert game.time_control == "40/900" and game.initial_clock_ms is None
    assert all(move.clock_remaining_ms is None and move.elapsed_ms is None for move in game.moves)


def test_same_file_in_batch_rename_receipt_and_reimport_after_deletion(importer: PGNImport) -> None:
    source = pgn()
    preview = build(importer, upload(source), upload(source, "copy.pgn"))
    main, copy = (file.games[0] for file in preview.files)
    assert main.status == "new" and copy.status == "duplicate" and copy.game_id == main.entry_id
    decision = confirm_game(main)
    first = importer.confirm(preview.token, decision)
    assert importer.confirm(preview.token, decision) == first
    with pytest.raises(ImportConflict, match="already confirmed"):
        importer.confirm(preview.token, Confirmation(decisions={}))
    renamed = build(importer, upload(source, "renamed.pgn"))
    assert renamed.files[0].games[0].game_id == main.entry_id
    assert renamed.counts["duplicate"] == 1
    assert importer.store.delete(main.entry_id)
    assert importer.confirm(preview.token, decision) == first
    with pytest.raises(ImportConflict, match="matching games changed"):
        importer.confirm(renamed.token, Confirmation(decisions={}))
    renewed = build(importer, upload(source, "renamed.pgn"))
    new = renewed.files[0].games[0]
    assert new.status == "new"
    assert importer.confirm(renewed.token, confirm_game(new)).counts["created"] == 1


def test_duplicate_of_skipped_entry_does_not_return_a_persisted_id(importer: PGNImport) -> None:
    source = upload(pgn())
    preview = build(importer, source, source)
    result = importer.confirm(preview.token, Confirmation(decisions={}))
    duplicate = result.files[1].games[0]
    assert duplicate.status == "duplicate" and duplicate.game_id is None and duplicate.warnings


def test_repeated_source_with_conflicting_decoding_preserves_evidence(importer: PGNImport) -> None:
    data = pgn(white="René").encode()
    initial = build(importer, upload(data))
    (first,) = initial.files[0].games
    importer.confirm(initial.token, confirm_game(first))
    original = importer.store.get(first.entry_id)
    assert original is not None
    alternate = build(importer, upload(data, encoding="windows-1252"))
    (changed,) = alternate.files[0].games
    assert changed.status == "conflict" and changed.game_id == first.entry_id
    assert "white_name" in changed.errors[0]
    with pytest.raises(InputError, match="source identity conflict"):
        importer.confirm(alternate.token, confirm_game(changed))
    assert importer.store.get(first.entry_id) == original


def test_distinct_historical_games_and_confirmed_metadata_conflicts(importer: PGNImport) -> None:
    original = build(importer, upload(pgn(headers='[WhiteElo "1500"]\n')))
    first = original.files[0].games[0]
    importer.confirm(original.token, confirm_game(first))
    assert importer.store.set_notes(first.entry_id, "User note")
    assert importer.store.set_diagnostic_inclusion(first.entry_id, included=False)

    other_day = build(importer, upload(pgn(day="2026.11.25")))
    assert other_day.counts["new"] == 1
    importer.confirm(other_day.token, confirm_game(other_day.files[0].games[0]))

    variant = pgn("1.e4 e5 2.Nf3 {Review later} 1-0", headers='[WhiteElo "1500"]\n')
    duplicate = build(importer, upload(variant))
    (entry,) = duplicate.files[0].games
    assert entry.status == "ambiguous" and len(entry.candidates) == 1
    assert entry.candidates[0].game_id == first.entry_id
    target = entry.candidates[0].game_id
    wrong_color = Confirmation(
        decisions={entry.entry_id: Choice(action="merge", color="black", target_game_id=target)}
    )
    with pytest.raises(InputError, match="same playing color"):
        importer.confirm(duplicate.token, wrong_color)
    good_color = Confirmation(
        decisions={entry.entry_id: Choice(action="merge", color="white", target_game_id=target)}
    )
    assert importer.confirm(duplicate.token, good_color).counts["merged"] == 1
    saved = importer.store.get(target)
    assert saved is not None and saved.notes == "User note" and not saved.included_in_diagnostics
    assert saved.additional_sources[0].original_pgn == variant

    conflicting_pgn = pgn(headers='[WhiteElo "1600"]\n')
    conflict = build(importer, upload(conflicting_pgn))
    (changed,) = conflict.files[0].games
    (candidate,) = changed.candidates
    assert changed.status == "conflict" and candidate.conflicts == ("white_rating",)
    assert not candidate.identity_conflicts
    with pytest.raises(InputError, match="same playing color"):
        importer.confirm(
            conflict.token,
            Confirmation(
                decisions={
                    changed.entry_id: Choice(action="merge", color="black", target_game_id=target)
                }
            ),
        )
    assert importer.store.get(target) == saved
    confirmed = importer.confirm(
        conflict.token,
        Confirmation(
            decisions={
                changed.entry_id: Choice(action="merge", color="white", target_game_id=target)
            }
        ),
    )
    assert confirmed.counts["merged"] == 1
    merged = importer.store.get(target)
    assert merged is not None
    assert merged.model_dump(exclude={"additional_sources"}) == saved.model_dump(
        exclude={"additional_sources"}
    )
    evidence = next(
        source for source in merged.additional_sources if source.original_pgn == conflicting_pgn
    )
    assert merged.white_rating == 1500
    assert evidence.source_metadata is not None
    assert isinstance(tags := evidence.source_metadata["tags"], dict)
    assert tags["WhiteElo"] == "1600"
    repeat = build(importer, upload(conflicting_pgn, "renamed.pgn"))
    assert repeat.counts["duplicate"] == 1 and repeat.files[0].games[0].game_id == target


@pytest.mark.parametrize(
    ("game", "blocking_fields"),
    [
        (pgn(white="Someone else"), None),
        (pgn(day="2026.11.21"), None),
        (pgn("1. d4 d5 1-0"), None),
        (pgn("1. e4 e5 2. Nf3 0-1", result="0-1"), ("result",)),
        (pgn(headers='[UTCDate "2026.11.20"]\n[UTCTime "08:00:01"]\n'), ("started_at_ms",)),
    ],
)
def test_merge_keeps_hard_identity_conflicts_protected(
    importer: PGNImport, game: str, blocking_fields: tuple[str, ...] | None
) -> None:
    initial = build(importer, upload(pgn(headers='[UTCDate "2026.11.20"]\n[UTCTime "08:00:00"]\n')))
    (first,) = initial.files[0].games
    importer.confirm(initial.token, confirm_game(first))
    saved = importer.store.get(first.entry_id)
    preview = build(importer, upload(game))
    (entry,) = preview.files[0].games
    if blocking_fields is None:
        assert entry.status == "new" and not entry.candidates
    else:
        (candidate,) = entry.candidates
        assert entry.status == "conflict" and candidate.identity_conflicts == blocking_fields
    merge = Choice(action="merge", color="white", target_game_id=first.entry_id)
    with pytest.raises(InputError, match="compatible merge target"):
        importer.confirm(preview.token, Confirmation(decisions={entry.entry_id: merge}))
    assert importer.store.get(first.entry_id) == saved


def test_same_batch_candidate_can_be_merged_only_into_a_confirmed_game(importer: PGNImport) -> None:
    preview = build(importer, upload(pgn() + "\n" + pgn("1. e4 e5 2. Nf3 {note} 1-0")))
    first, second = preview.files[0].games
    (candidate,) = second.candidates
    assert candidate.pending and candidate.game_id == first.entry_id
    merge = Choice(action="merge", color="white", target_game_id=candidate.game_id)
    with pytest.raises(InputError, match="target was created"):
        importer.confirm(preview.token, Confirmation(decisions={second.entry_id: merge}))
    receipt = importer.confirm(
        preview.token,
        Confirmation(
            decisions={
                first.entry_id: Choice(action="create", color="white"),
                second.entry_id: merge,
            }
        ),
    )
    assert receipt.counts["created"] == 1 and receipt.counts["merged"] == 1


def test_concurrent_confirmation_rechecks_the_committed_database(importer: PGNImport) -> None:
    parallel = PGNImport(importer.store, importer.profiles)
    one = build(importer, upload(pgn()))
    two = build(parallel, upload(pgn(), "duplicate.pgn"))

    def commit(data: tuple[PGNImport, Preview]) -> str:
        service, preview = data
        try:
            service.confirm(preview.token, confirm_game(preview.files[0].games[0]))
        except ImportConflict:
            return "stale"
        return "committed"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(commit, [(importer, one), (parallel, two)])) == [
            "committed",
            "stale",
        ]
    assert build(importer, upload(pgn())).counts["duplicate"] == 1


def test_cancellation_expiry_and_batch_rollback(
    importer: PGNImport, monkeypatch: pytest.MonkeyPatch
) -> None:
    preview = build(importer, upload(pgn()))
    importer.cancel(preview.token)
    with pytest.raises(ImportConflict, match="cancelled"):
        importer.confirm(preview.token, confirm_game(preview.files[0].games[0]))
    now = 0.0
    monkeypatch.setattr("backend.modules.games.pgn_import.monotonic", lambda: now)
    short = build(importer, upload(pgn()))
    now = 901.0
    with pytest.raises(ImportConflict, match="expired"):
        importer.confirm(short.token, confirm_game(short.files[0].games[0]))

    preview = build(importer, upload(pgn() + "\n" + pgn(day="2026.11.21")))
    first, second = preview.files[0].games
    choices = Confirmation(
        decisions={row.entry_id: Choice(action="create", color="white") for row in (first, second)}
    )
    original = GameStore.insert_game

    def broken(store: GameStore, connection: Connection, game: Game) -> None:
        original(store, connection, game)
        if game.id == second.entry_id:
            connection.execute(text("UPDATE game SET variant = 'invalid'"))

    with monkeypatch.context() as scoped:
        scoped.setattr(GameStore, "insert_game", broken)
        with pytest.raises(IntegrityError):
            importer.confirm(preview.token, choices)
    assert all(importer.store.get(row.entry_id) is None for row in (first, second))
    assert importer.confirm(preview.token, choices).counts["created"] == 2


def test_batch_and_encoding_limits(importer: PGNImport) -> None:
    preview = build(importer, upload(b"x" * (MAX_FILE_BYTES + 1)), upload(b"a\x00b", "binary.pgn"))
    assert [file.file_error for file in preview.files] == [
        "File exceeds 1 MiB.",
        "File contains binary data, a misplaced BOM or unsupported control codes.",
    ]
    too_many = upload("1. e4 *\n\n" * 501)
    with pytest.raises(InputError, match="500 game"):
        build(importer, too_many)


def test_imported_games_survive_backup_with_training_data(
    importer: PGNImport, tmp_path: Path
) -> None:
    engine: Engine = importer.store.engine
    _, _, planner, sessions = initialize(engine)
    today = date.fromisoformat(DAY)
    planner.calendar_today = sessions.today = lambda: today
    scheduled = mission(planner.save(TrainingPlan.model_validate(plan())).model_dump())
    session = sessions.start(StartSession(mission_id=scheduled["id"], day=today))
    assert session.current_id is not None
    sessions.apply(
        session.id,
        ExerciseCommand(
            revision=session.revision,
            action="finish",
            exercise_id=session.current_id,
            record=ExerciseRecord(notes="Preserve the training history."),
        ),
    )
    backups = BackupService(tmp_path / "library.db")
    before = backups.export(engine)
    received = build(importer, upload(pgn()))
    entry = received.files[0].games[0]
    importer.confirm(received.token, confirm_game(entry))
    after = backups.export(engine)
    before_tables, after_tables = before["tables"], after["tables"]
    assert isinstance(before_tables, dict) and isinstance(after_tables, dict)
    assert {
        key: value
        for key, value in after_tables.items()
        if not key.startswith("game") and key != "analytics_revision"
    } == {
        key: value
        for key, value in before_tables.items()
        if not key.startswith("game") and key != "analytics_revision"
    }
    assert before_tables["analytics_revision"] == [{"game_id": "", "revision": 0}]
    revisions = {row["game_id"]: row["revision"] for row in after_tables["analytics_revision"]}
    assert set(revisions) == {"", entry.entry_id.hex}
    assert revisions[""] == revisions[entry.entry_id.hex] > 0
    snapshot = backups.create("manual")
    record = importer.store.get(entry.entry_id)
    assert importer.store.delete(entry.entry_id)
    staged = backups.prepare(backups.listed(snapshot.id), initialize)
    backups.restore(staged.token, engine)
    assert record is not None and importer.store.get(entry.entry_id) == record
    assert backups.export(engine)["tables"] == after_tables


@pytest.mark.anyio
async def test_offline_import_api_validation_cancellation_and_restore(tmp_path: Path) -> None:
    document = PreviewRequest(files=[upload(pgn())]).model_dump(mode="json")
    async with run_app(tmp_path / "db") as client:
        invalid_origin = await client.post(f"{API}/preview", json=document)
        assert invalid_origin.status_code == 403
        assert (
            await client.post(f"{API}/preview", json=document, headers=HEADERS)
        ).status_code == 409
        assert (await client.post("/api/configuration", json=payload(), headers=HEADERS)).is_success
        assert (
            await client.post(f"{API}/preview", content="bad", headers=HEADERS)
        ).status_code == 415
        invalid = await client.post(f"{API}/preview", json={"files": []}, headers=HEADERS)
        assert invalid.status_code == 422
        oversized = await client.post(
            f"{API}/preview",
            content=b" " * (3 * 1024**2 + 1),
            headers=HEADERS | {"Content-Type": "application/json"},
        )
        assert oversized.status_code == 413

        async def make_preview() -> dict[str, Any]:
            response = await client.post(f"{API}/preview", json=document, headers=HEADERS)
            assert response.is_success and response.headers["cache-control"] == "no-store"
            data: dict[str, Any] = response.json()
            return data

        preview = await make_preview()
        entry = preview["files"][0]["games"][0]["entry_id"]
        url = f"{API}/{preview['token']}"
        assert (
            await client.post(
                f"{url}/confirm", headers=HEADERS, json={"decisions": {entry: {"action": "create"}}}
            )
        ).status_code == 422
        assert (await client.delete(url, headers=HEADERS)).status_code == 204
        assert (
            await client.post(f"{url}/confirm", headers=HEADERS, json={"decisions": {}})
        ).status_code == 409

        preview = await make_preview()
        entry = preview["files"][0]["games"][0]["entry_id"]
        snapshot = (await client.post("/api/backups", headers=HEADERS)).json()
        staged = (
            await client.post(f"/api/backups/{snapshot['id']}/preview", headers=HEADERS)
        ).json()
        assert (
            await client.post(
                "/api/backups/restore", json={"token": staged["token"]}, headers=HEADERS
            )
        ).status_code == 204
        approval = {"decisions": {entry: {"action": "create", "color": "white"}}}
        assert (
            await client.post(f"{API}/{preview['token']}/confirm", headers=HEADERS, json=approval)
        ).status_code == 409
        preview = await make_preview()
        entry = preview["files"][0]["games"][0]["entry_id"]
        reply = await client.post(
            f"{API}/{preview['token']}/confirm",
            headers=HEADERS,
            json={"decisions": {entry: {"action": "create", "color": "white"}}},
        )
        assert reply.is_success and reply.json()["counts"]["created"] == 1
        exported = (await client.get("/api/backups/export")).json()
        assert exported["tables"]["game_source"][0]["original_pgn"] == pgn()
