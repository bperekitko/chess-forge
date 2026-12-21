import asyncio
import sqlite3
from collections.abc import AsyncIterator
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import chess
import httpx
import pytest
from backup_helpers import pre_update_snapshot
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from test_configuration import HEADERS, ORIGIN, payload
from test_pgn_import import build, confirm_game, upload

from backend.app import create_app, initialize
from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.backup.service import BackupService
from backend.modules.games.chess_com.client import BASE, Cache, ChessComClient, ProviderError
from backend.modules.games.chess_com.models import (
    Confirmation,
    Filters,
    ReviewAction,
    ReviewDecision,
)
from backend.modules.games.chess_com.repository import Conflict, Repository
from backend.modules.games.chess_com.service import ChessCom
from backend.modules.games.pgn_import import PGNImport
from backend.modules.games.store import GameStore
from backend.modules.profile.schema import Configuration

API = "/api/game-sources/chess-com"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def record(
    identity: int,
    day: str,
    *,
    minute: int = 0,
    owner: str = "alice",
    opponent: str | None = None,
    color: str = "white",
    time_class: str = "rapid",
    rated: bool = True,
    clock: str = "600",
    kind: str = "live",
    moves: tuple[str, ...] = ("e4", "e5"),
) -> dict[str, Any]:
    stamp = datetime.fromisoformat(day).replace(tzinfo=UTC) + timedelta(minutes=minute)
    opponent = opponent or f"opponent-{identity}"
    white, black = (owner, opponent) if color == "white" else (opponent, owner)
    url = f"https://www.chess.com/game/{kind}/{identity}"
    pgn_text = (
        f'[White "{white}"]\n[Black "{black}"]\n[Result "1-0"]\n'
        f'[UTCDate "{stamp:%Y.%m.%d}"]\n[UTCTime "{stamp:%H:%M:%S}"]\n'
        f'[WhiteElo "1500"]\n[BlackElo "1600"]\n[Link "{url}"]\n'
        f'[TimeControl "{clock}"]\n'
        f"\n1. {' '.join(moves)} 1-0\n"
    )
    board = chess.Board()
    for san in moves:
        board.push_san(san)
    return {
        "url": url,
        "pgn": pgn_text,
        "rules": "chess",
        "rated": rated,
        "time_class": time_class,
        "time_control": clock,
        "fen": board.fen(en_passant="fen"),
        "initial_setup": chess.STARTING_FEN,
        "end_time": int(stamp.timestamp()) + 3600,
        "white": {"username": white, "result": "win", "rating": 1507},
        "black": {"username": black, "result": "resigned", "rating": 1590},
    }


class PubAPI:
    def __init__(self) -> None:
        self.players: dict[str, dict[str, Any]] = {
            "alice": {"username": "Alice", "player_id": 41, "status": "basic"},
            "bob": {"username": "bob", "player_id": 42, "status": "premium"},
            "closed": {"username": "closed", "player_id": 43, "status": "closed:abuse"},
        }
        self.months: dict[str, dict[str, list[Any]]] = {"alice": {}, "bob": {}}
        self.override: dict[str, httpx.Response | Exception] = {}
        self.cache: dict[str, dict[str, str]] = {}
        self.requests: list[httpx.Request] = []
        self.wait_path: str | None = None
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def dispatch(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.scheme == "https" and request.url.host == "api.chess.com"
        assert not request.url.query and "authorization" not in request.headers
        assert request.headers.get("accept-encoding") == "identity"
        assert request.url.path.startswith("/pub/player/")
        path = request.url.path.removeprefix("/pub/player/")
        if path == self.wait_path:
            self.entered.set()
            await self.release.wait()
        if path in self.override:
            result = self.override[path]
            if isinstance(result, Exception):
                raise result
            return result
        name, _, suffix = path.partition("/")
        if not suffix:
            if name in self.players:
                return httpx.Response(200, json=self.players[name])
            return httpx.Response(404)
        if suffix == "games/archives":
            response = {"archives": [f"{BASE}{name}/games/{m}" for m in self.months[name]]}
        else:
            assert suffix.startswith("games/")
            response = {"games": self.months[name][suffix.removeprefix("games/")]}
        return httpx.Response(200, json=response, headers=self.cache.get(path))

    def client(self) -> ChessComClient:
        return ChessComClient(transport=httpx.MockTransport(self.dispatch))

    def paths(self) -> list[str]:
        return [r.url.path.removeprefix("/pub/player/") for r in self.requests]


@pytest.fixture
async def setup(tmp_path: Path) -> AsyncIterator[tuple[ChessCom, PubAPI, Path]]:
    database = tmp_path / "combined.db"
    engine = create_database_engine(database)
    migrate_database(engine, database)
    profile, _, _, _ = initialize(engine)
    setup = payload()
    setup["profile"] = {"display_name": "Test Player", "chess_com_username": "Alice"}
    profile.create(Configuration.model_validate(setup))
    api = PubAPI()
    service = ChessCom(Repository(GameStore(engine), profile), api.client(), RestoreGate())
    try:
        yield service, api, database
    finally:
        if service.task:
            await asyncio.gather(service.task, return_exceptions=True)
        await service.client.close()
        engine.dispose()


async def run(service: ChessCom) -> Any:
    await service.start()
    assert service.task is not None
    await service.task
    configured = (await service.status()).account
    assert configured is not None
    return configured.state


async def save_account(service: ChessCom, name: str = "alice", **kwargs: Any) -> Any:
    return await service.configure(
        Confirmation(username=name, confirmed=True, filters=Filters(**kwargs))
    )


def total(service: ChessCom) -> int:
    with service.repo.engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(service.repo.games.games)) or 0


@pytest.mark.anyio
async def test_account_confirmation_validation_and_switch_preserve_games(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    assert (await service.status()).suggested_username == "Alice" and not api.requests
    with pytest.raises(Conflict, match="Confirm"):
        await service.start()
    for name in ("missing", "closed"):
        with pytest.raises(ProviderError, match="unavailable|closed"):
            await save_account(service, name)
    api.override["alice"] = httpx.ConnectError("offline")
    with pytest.raises(ProviderError, match="Unable to reach"):
        await save_account(service)
    assert (await service.status()).account is None
    del api.override["alice"]
    initial = await save_account(service, "Alice")
    assert initial.username == "alice" and initial.player_id == 41
    assert initial.filters == Filters()
    api.months["alice"] = {"2025/03": [record(1, "2025-03-02")]}
    assert (await run(service)).progress.imported == 1
    unchanged = await save_account(service)
    assert unchanged.generation == initial.generation and unchanged.state.initial_complete
    next_account = await save_account(service, "bob")
    assert next_account.generation != unchanged.generation
    assert not next_account.state.initial_complete and total(service) == 1
    api.months["bob"] = {"2025/03": [record(2, "2025-03-03", owner="bob", color="black")]}
    assert (await run(service)).progress.imported == 1
    game_id = service.repo.games.find_by_source("chess_com", "live:2")
    assert game_id is not None
    game = service.repo.games.get(game_id)
    assert game is not None and game.user_color == "black" and game.black_name == "bob"
    assert total(service) == 2


@pytest.mark.anyio
async def test_username_reassignment_blocks_sync_until_explicit_reconfirmation(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    initial = await save_account(service)
    original = record(1, "2025-03-02")
    api.months["alice"] = {"2025/03": [original]}
    await run(service)
    existing = service.repo.games.find_by_source("chess_com", "live:1")
    assert existing is not None
    saved = service.repo.games.get(existing)

    api.players["alice"]["player_id"] = 99
    api.months["alice"]["2025/03"] = [record(2, "2025-03-03")]
    api.requests.clear()
    state = await run(service)
    assert api.paths() == ["alice"]
    assert state.status == "reconfirmation_required" and state.retry_at is None
    assert state.initial_complete and total(service) == 1
    account = (await service.status()).account
    assert account is not None
    assert account.generation == initial.generation and account.player_id == 41

    account = await service.filters(Filters(count=50))
    assert account.state.status == "reconfirmation_required"
    api.players["alice"]["player_id"] = 41
    with pytest.raises(Conflict, match="Confirm the account again"):
        await service.start()
    assert api.paths() == ["alice"]

    api.players["alice"]["player_id"] = 99
    confirmed = await save_account(service, count=50)
    assert confirmed.player_id == 99 and confirmed.generation != account.generation
    assert (await run(service)).progress.imported == 1
    assert service.repo.games.get(existing) == saved and total(service) == 2


@pytest.mark.anyio
async def test_interrupted_player_validation_rechecks_identity_on_resume(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    initial = await save_account(service)
    api.months["alice"] = {"2025/03": [record(1, "2025-03-02")]}
    api.requests.clear()
    api.wait_path = "alice"
    await service.start()
    await asyncio.wait_for(api.entered.wait(), 2)
    assert service.task is not None
    service.task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await service.task
    account = (await service.status()).account
    assert account is not None and account.state.status == "interrupted"
    assert api.paths() == ["alice"] and total(service) == 0

    api.wait_path = None
    api.players["alice"]["player_id"] = 99
    assert (await run(service)).status == "reconfirmation_required"
    assert api.paths() == ["alice", "alice"] and total(service) == 0
    # An explicit confirmation of the original account also clears the block.
    api.players["alice"]["player_id"] = 41
    confirmed = await save_account(service)
    assert confirmed.generation != initial.generation and confirmed.state.status == "idle"
    assert (await run(service)).progress.imported == 1


@pytest.mark.anyio
async def test_initial_latest_100_are_selected_by_end_time_and_filter(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    old = [record(1000 + i, "2025-02-26", minute=i) for i in range(50)]
    current = [record(2000 + i, "2025-03-08", minute=i) for i in range(80)]
    later_blitz = record(5050, "2025-03-09", time_class="blitz")
    later_unrated = record(5051, "2025-03-10", rated=False)
    api.months["alice"] = {
        "2025/01": [record(999, "2025-01-03")],
        "2025/02": old,
        "2025/03": [*current[::2], later_blitz, later_unrated, *current[1::2], old[-1]],
    }
    state = await run(service)
    assert state.status == "completed" and state.initial_selected == 100
    assert state.progress.imported == total(service) == 100
    assert state.cutoff and state.cutoff[1] == "live:1030"
    assert service.repo.games.find_by_source("chess_com", "live:1029") is None
    assert service.repo.games.find_by_source("chess_com", "live:5051") is None
    assert api.paths()[-2:] == ["alice/games/2025/03", "alice/games/2025/02"]
    state = await run(service)
    assert state.progress.imported == 0 and total(service) == 100
    assert "alice/games/2025/01" not in api.paths()


@pytest.mark.anyio
async def test_rapid_sync_imports_increment_and_no_increment_games(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    clocks = ["600", "600+5", "900+5", "900+10", "120+12"]
    api.months["alice"] = {
        "2025/03": [
            record(index, "2025-03-08", minute=index, clock=clock)
            for index, clock in enumerate(clocks, 1)
        ]
    }

    state = await run(service)

    assert state.progress.imported == len(clocks)
    assert state.progress.malformed == 0
    for index, clock in enumerate(clocks, 1):
        game_id = service.repo.games.find_by_source("chess_com", f"live:{index}")
        assert game_id is not None
        stored = service.repo.games.get(game_id)
        assert stored is not None
        assert (stored.time_class, stored.time_control) == ("rapid", clock)


@pytest.mark.anyio
async def test_repeated_sync_keeps_selection_boundary_for_games_tied_on_end_time(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service, count=2)
    api.months["alice"] = {
        "2025/03": [record(identity, "2025-03-08") for identity in (1, 2, 3)],
    }
    initial = await run(service)
    assert initial.cutoff and initial.cutoff[1] == "live:2"
    again = await run(service)
    assert again.progress.imported == 0 and total(service) == 2
    assert service.repo.games.find_by_source("chess_com", "live:1") is None


@pytest.mark.anyio
async def test_custom_filters_and_incremental_month_boundary_with_late_games(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(
        service,
        count=3,
        time_class="daily",
        rating="unrated",
        since=date(2025, 1, 15),
        until=date(2025, 3, 5),
    )
    jane = record(10, "2025-01-15", kind="daily", time_class="daily", rated=False, clock="1/86400")
    api.months["alice"] = {
        "2024/12": [],
        "2025/01": [record(9, "2025-01-14", kind="daily", time_class="daily", rated=False), jane],
        "2025/02": [],
    }
    assert (await run(service)).progress.imported == 1
    api.months["alice"]["2025/02"].append(
        record(11, "2025-02-28", kind="daily", time_class="daily", rated=False)
    )
    api.months["alice"]["2025/03"] = [
        jane,
        record(12, "2025-03-01", kind="daily", time_class="daily", rated=False),
        record(13, "2025-03-07", kind="daily", time_class="daily", rated=False),
    ]
    state = await run(service)
    assert state.progress.imported == 2 and total(service) == 3
    assert "alice/games/2024/12" not in api.paths()
    assert service.repo.games.find_by_source("chess_com", "daily:13") is None


@pytest.mark.anyio
async def test_rate_limit_partial_progress_and_recovery_after_interruption(
    setup: tuple[ChessCom, PubAPI, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, api, _ = setup
    now = 1760000000
    monkeypatch.setattr("backend.modules.games.chess_com.service.time", lambda: now)
    await save_account(service, count=2)
    api.months["alice"] = {
        "2025/03": [record(1, "2025-03-10")],
        "2025/02": [record(2, "2025-02-01")],
    }
    api.override["alice/games/2025/02"] = httpx.Response(429, headers={"Retry-After": "120"})
    monkeypatch.setattr("backend.modules.games.chess_com.client.time", lambda: now)
    state = await run(service)
    assert state.status == "retry" and state.retry_at == now + 120
    assert state.initial_selected == total(service) == 1
    with pytest.raises(Conflict, match="retry time"):
        await service.start()
    now += 121
    del api.override["alice/games/2025/02"]
    # Recreate the service to model a process interruption while retaining committed SQLite state.
    restarted = ChessCom(service.repo, api.client(), RestoreGate())
    try:
        state = await run(restarted)
        assert state.status == "completed" and state.initial_selected == total(restarted) == 2
        assert api.paths().count("alice/games/2025/03") == 1
    finally:
        await restarted.client.close()


@pytest.mark.anyio
async def test_cancelled_job_resumes_from_its_committed_archive(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service, count=2)
    api.months["alice"] = {
        "2025/03": [record(1, "2025-03-10")],
        "2025/02": [record(2, "2025-02-01")],
    }
    api.wait_path = "alice/games/2025/02"
    await service.start()
    await asyncio.wait_for(api.entered.wait(), 2)
    assert service.task is not None and total(service) == 1
    service.task.cancel()
    await asyncio.gather(service.task, return_exceptions=True)
    state = (await service.status()).account
    assert state is not None and state.state.status == "interrupted"
    api.wait_path = None
    recovered = ChessCom(service.repo, api.client(), RestoreGate())
    try:
        assert (await run(recovered)).status == "completed"
        assert total(recovered) == 2
        assert api.paths().count("alice/games/2025/03") == 1
    finally:
        await recovered.client.close()


@pytest.mark.anyio
async def test_freshness_conditional_requests_timeouts_and_invalid_url_are_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = PubAPI()
    api.months["alice"] = {"2025/01": []}
    index_path = "alice/games/archives"
    archive_path = "alice/games/2025/01"
    api.cache[index_path] = {"Cache-Control": "public, max-age=120", "Age": "10", "ETag": '"v1"'}
    client = api.client()
    try:
        months, response = await client.archive_index("alice", Cache())
        assert months == ["2025/01"] and response.cache.etag == '"v1"'
        assert (await client.archive_index("alice", response.cache))[0] is None
        assert api.paths().count(index_path) == 1
        api.override[index_path] = httpx.Response(304, headers={"Cache-Control": "max-age=20"})
        assert (await client.archive_index("alice", Cache(etag='"v1"')))[0] is None
        assert api.requests[-1].headers["if-none-match"] == '"v1"'
        api.override[archive_path] = httpx.ReadTimeout("too slow")
        with pytest.raises(ProviderError, match="timed out"):
            await client.archive("alice", "2025/01", Cache())
        api.override[archive_path] = httpx.Response(200, content=b"not a JSON response")
        with pytest.raises(ProviderError, match="malformed JSON"):
            await client.archive("alice", "2025/01", Cache())
        api.override[archive_path] = httpx.Response(302, headers={"Location": "http://localhost/"})
        with pytest.raises(ProviderError, match="302"):
            await client.archive("alice", "2025/01", Cache())
        with pytest.raises(ValueError, match="Invalid Chess.com"):
            await client.player("alice/../../")
        api.override[index_path] = httpx.Response(
            200,
            json={
                "archives": ["https://api.chess.com.evil.example/pub/player/alice/games/2025/01"]
            },
        )
        with pytest.raises(ProviderError, match="archive index"):
            await client.archive_index("alice", Cache())
        monkeypatch.setattr("backend.modules.games.chess_com.client.MAX_ARCHIVE_BYTES", 32)
        api.override[archive_path] = httpx.Response(200, content=b" " * 33)
        with pytest.raises(ProviderError, match="exceeds"):
            await client.archive("alice", "2025/01", Cache())
    finally:
        await client.close()


@pytest.mark.anyio
async def test_bad_records_report_individual_failures_without_losing_valid_games(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service, time_class=None, rating="any")
    valid = record(1, "2025-01-01")
    missing = record(2, "2025-01-02", color="black")
    del missing["rated"], missing["fen"], missing["time_class"]
    missing["pgn"] = missing["pgn"].replace('[BlackElo "1600"]\n', "")
    bad_fen = record(3, "2025-01-03") | {"fen": chess.STARTING_FEN}
    missing_pgn = record(4, "2025-01-04") | {"pgn": None}
    variant = record(5, "2025-01-05") | {"rules": "chess960"}
    wrong_result = record(6, "2025-01-06")
    wrong_result["white"]["result"] = "timeout"
    historical_fen = record(7, "2025-01-07")
    historical_fen["fen"] = " ".join(historical_fen["fen"].split()[:4])
    historical_counters = record(8, "2025-01-08")
    position = historical_counters["fen"].split()
    historical_counters["fen"] = " ".join([*position[:4], "7", position[5]])
    illegal_moves = record(9, "2025-01-09")
    illegal_moves["pgn"] = illegal_moves["pgn"].replace("e4 e5", "e4 e8")
    api.months["alice"] = {
        "2025/01": [
            valid,
            missing,
            bad_fen,
            missing_pgn,
            variant,
            wrong_result,
            historical_fen,
            historical_counters,
            illegal_moves,
            "not a game",
        ]
    }
    state = await run(service)
    assert state.progress.imported == total(service) == 4
    assert state.progress.malformed == 5 and state.progress.unsupported == 1
    details = {issue.external_id: issue.reason for issue in state.progress.errors}
    assert "final FEN" in details["live:3"] and "result codes" in details["live:6"]
    assert "Illegal or inconsistent move" in details["live:9"]
    assert state.progress.warnings == 1
    assert "move counters" in state.progress.record_warnings[0].reason
    identity = service.repo.games.find_by_source("chess_com", "live:2")
    assert identity is not None
    game = service.repo.games.get(identity)
    assert game is not None and game.rated is None and game.black_rating is None
    assert game.time_class is None and game.user_color == "black"
    record_metadata = game.primary_source.source_metadata
    assert record_metadata is not None and record_metadata["provider"] == missing


def local_game(service: ChessCom, text: str, *, color: Any = "white") -> Any:
    importer = PGNImport(service.repo.games, service.repo.profiles)
    preview = build(importer, upload(text))
    selected = preview.files[0].games[0]
    importer.confirm(preview.token, confirm_game(selected, color))
    return selected.entry_id


def with_uuid_link(game: dict[str, Any]) -> dict[str, Any]:
    identity = "43735ca7-eda4-11f1-85e4-2495a101000f"
    link = game["url"].rsplit("/", 1)[0] + "/" + identity
    return {
        **game,
        "uuid": identity,
        "pgn": game["pgn"].replace(f'[Link "{game["url"]}"]', f'[Link "{link}"]'),
    }


@pytest.mark.anyio
async def test_uuid_pgn_links_preserve_numeric_identity_and_reject_contradictions(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service, time_class=None)
    valid = with_uuid_link(record(1, "2025-03-08"))
    daily = with_uuid_link(
        record(2, "2025-03-08", kind="daily", time_class="daily", clock="1/86400")
    )
    absent = with_uuid_link(record(3, "2025-03-08"))
    del absent["uuid"]
    different_uuid = with_uuid_link(record(4, "2025-03-08"))
    different_uuid["uuid"] = "cdc1bed1-eda1-11f1-aeab-4da91a01000f"
    wrong_kind = with_uuid_link(record(5, "2025-03-08"))
    wrong_kind["pgn"] = wrong_kind["pgn"].replace("/game/live/", "/game/daily/")
    foreign = with_uuid_link(record(6, "2025-03-08"))
    foreign["pgn"] = foreign["pgn"].replace("www.chess.com/game/", "example.com/game/")
    wrong_number = record(7, "2025-03-08")
    wrong_number["pgn"] = wrong_number["pgn"].replace("/game/live/7", "/game/live/99")
    api.months["alice"] = {
        "2025/03": [valid, daily, absent, different_uuid, wrong_kind, foreign, wrong_number]
    }

    state = await run(service)
    assert state.progress.imported == 2 and state.progress.malformed == 5
    for provider_id, observed in (("live:1", valid), ("daily:2", daily)):
        identity = service.repo.games.find_by_source("chess_com", provider_id)
        assert identity is not None
        saved = service.repo.games.get(identity)
        assert saved is not None
        assert saved.primary_source.original_pgn == observed["pgn"]
        assert saved.primary_source.source_url == observed["url"]
    for number in range(3, 8):
        assert service.repo.games.find_by_source("chess_com", f"live:{number}") is None


@pytest.mark.anyio
async def test_legacy_archive_checkpoint_is_rebuilt_once_after_uuid_link_fix(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service, count=3)
    latest = "alice/games/2025/03"
    older = "alice/games/2025/01"
    api.cache[latest] = api.cache[older] = {
        "Cache-Control": "public, max-age=3600",
        "ETag": '"unchanged"',
    }
    api.months["alice"] = {"2025/01": [], "2025/03": [record(1, "2025-03-08")]}
    previous = await run(service)
    assert previous.initial_complete and previous.initial_selected == 1
    original = service.repo.games.find_by_source("chess_com", "live:1")
    assert original is not None
    assert service.repo.games.set_notes(original, "Keep these notes")
    with service.repo.engine.begin() as connection:
        connection.execute(
            service.repo.accounts.update().values(
                state=previous.model_dump(mode="json", exclude={"archive_parser_revision"})
            )
        )
    api.months["alice"]["2025/01"] = [with_uuid_link(record(2, "2025-01-08"))]
    api.requests.clear()

    recovered = await run(service)
    assert recovered.progress.imported == 1 and recovered.progress.duplicate == 1
    assert recovered.initial_complete and recovered.initial_selected == 2
    assert latest in api.paths() and older in api.paths()
    assert all("if-none-match" not in request.headers for request in api.requests)
    assert service.repo.games.find_by_source("chess_com", "live:2") is not None
    preserved = service.repo.games.get(original)
    assert preserved is not None and preserved.notes == "Keep these notes"

    api.requests.clear()
    await run(service)
    assert latest not in api.paths() and older not in api.paths()
    assert total(service) == 2


@pytest.mark.anyio
async def test_exact_url_auto_link_and_exact_provider_conflict(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    shared = record(1, "2025-03-08")
    existing = local_game(service, shared["pgn"])
    assert service.repo.games.set_notes(existing, "My notes")
    assert service.repo.games.set_diagnostic_inclusion(existing, included=False)
    api.months["alice"] = {"2025/03": [shared]}
    state = await run(service)
    assert state.progress.linked == 1 and total(service) == 1
    saved = service.repo.games.get(existing)
    assert saved is not None and not saved.included_in_diagnostics and saved.notes == "My notes"
    assert (
        saved.primary_source.provider == "pgn"
        and saved.additional_sources[0].provider == "chess_com"
    )
    assert (await run(service)).progress.duplicate == 1
    changed = shared | {"rated": False, "pgn": shared["pgn"].replace("1500", "1550")}
    api.months["alice"]["2025/03"] = [changed]
    assert (await run(service)).progress.review == 1
    (review,) = await service.reviews(0, 10)
    (detail,) = await service.reviews(0, 1, review.id)
    assert review.reason == "provider_conflict" and detail.original_pgn == changed["pgn"]
    with pytest.raises(Conflict, match="already belongs"):
        await service.decide(review.id, ReviewDecision(action="keep_separate"))
    await service.decide(review.id, ReviewDecision(action="skip"))
    assert service.repo.games.get(existing) == saved
    assert (await run(service)).progress.duplicate == 1 and not await service.reviews(0, 10)


@pytest.mark.anyio
async def test_ambiguity_requires_review_and_metadata_only_merge_preserves_canonical(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    original = record(1, "2025-03-08")
    without_link = original["pgn"].replace(f'[Link "{original["url"]}"]\n', "")
    one = local_game(service, without_link)
    two_record = record(2, "2025-03-09")
    two = local_game(service, two_record["pgn"].replace("1500", "1400"))
    third = record(3, "2025-03-10")
    local_game(service, third["pgn"].replace(f'[Link "{third["url"]}"]\n', ""))
    api.months["alice"] = {"2025/03": [original, two_record, third]}
    state = await run(service)
    assert state.progress.review == 3 and state.progress.linked == 0
    queue = {item.external_id: item for item in await service.reviews(0, 10)}
    assert queue["live:1"].reason == "ambiguous"
    assert queue["live:2"].reason == "metadata_conflict"
    assert queue["live:2"].candidates[0].metadata_conflicts == ["white_rating"]
    assert (
        await service.decide(queue["live:1"].id, ReviewDecision(action="link", target_game_id=one))
        == one
    )
    assert (
        await service.decide(queue["live:2"].id, ReviewDecision(action="link", target_game_id=two))
        == two
    )
    separate = await service.decide(queue["live:3"].id, ReviewDecision(action="keep_separate"))
    assert separate is not None and total(service) == 4
    game = service.repo.games.get(two)
    assert game is not None and game.white_rating == 1400
    assert game.additional_sources[0].original_pgn == two_record["pgn"]
    assert not await service.reviews(0, 10)
    await service.delete_game(two)
    with service.repo.engine.connect() as connection:
        assert (
            connection.scalar(
                select(service.repo.reviews.c.id).where(
                    service.repo.reviews.c.external_id == "live:2"
                )
            )
            is None
        )


@pytest.mark.anyio
async def test_verified_identity_and_color_conflict_block_merge(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    original = record(1, "2025-03-08")
    existing = local_game(service, original["pgn"].replace("e4 e5", "d4 d5"), color="black")
    api.months["alice"] = {"2025/03": [original]}
    assert (await run(service)).progress.review == 1
    (review,) = await service.reviews(0, 10)
    assert review.reason == "identity_conflict"
    assert review.candidates[0].blockers == ["moves", "user_color"]
    with pytest.raises(Conflict):
        await service.decide(review.id, ReviewDecision(action="link", target_game_id=existing))
    new = await service.decide(review.id, ReviewDecision(action="keep_separate"))
    assert new is not None and new != existing and total(service) == 2


@pytest.mark.anyio
async def test_exact_url_does_not_override_a_one_second_start_conflict(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    observed = record(1, "2025-03-08")
    local_game(service, observed["pgn"].replace('[UTCTime "00:00:00"]', '[UTCTime "00:00:01"]'))
    api.months["alice"] = {"2025/03": [observed]}
    state = await run(service)
    assert state.progress.linked == 0 and state.progress.review == 1 and total(service) == 1
    (review,) = await service.reviews(0, 10)
    assert review.candidates[0].verified_url
    assert review.candidates[0].blockers == ["started_at_ms"]


@pytest.mark.anyio
async def test_deletion_suppression_normal_sync_and_explicit_restore_after_account_change(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    api.months["alice"] = {"2025/03": [record(1, "2025-03-08")]}
    await run(service)
    game_id = service.repo.games.find_by_source("chess_com", "live:1")
    assert game_id is not None
    await service.delete_game(game_id)
    (suppressed,) = await service.suppressions(0, 10)
    assert suppressed.external_id == "live:1" and suppressed.month == "2025/03"
    assert (await run(service)).progress.suppressed == 1 and total(service) == 0
    api.players["alice"]["player_id"] = 99
    with pytest.raises(Conflict, match="Confirm the account again"):
        await service.restore_game("live:1")
    assert api.paths()[-1] == "alice"
    assert await service.suppressions(0, 10) == [suppressed]
    await save_account(service, "bob")
    api.players["alice"]["player_id"] = 41
    api.months["alice"]["2025/03"] *= 2
    assert await service.restore_game("live:1") == "imported"
    assert total(service) == 1 and not await service.suppressions(0, 10)


@pytest.mark.anyio
@pytest.mark.parametrize("decision", ["skip", "keep_separate", "link"])
async def test_explicit_restore_reopens_identical_review_after_account_change(
    setup: tuple[ChessCom, PubAPI, Path], decision: ReviewAction
) -> None:
    service, api, _ = setup
    await save_account(service)
    original = record(1, "2025-03-08")
    candidate = local_game(service, original["pgn"].replace(f'[Link "{original["url"]}"]\n', ""))
    api.months["alice"] = {"2025/03": [original]}
    await run(service)
    (review,) = await service.reviews(0, 10)
    target = candidate if decision == "link" else None
    saved = await service.decide(review.id, ReviewDecision(action=decision, target_game_id=target))
    reviews = service.repo.reviews
    with service.repo.engine.connect() as connection:
        prior = dict(connection.execute(select(reviews)).mappings().one())
    if saved is not None:
        await service.delete_game(saved)
        if decision == "link":
            # Re-create the local candidate whose logical game was intentionally deleted.
            candidate = local_game(
                service, original["pgn"].replace(f'[Link "{original["url"]}"]\n', "")
            )
        with service.repo.engine.begin() as connection:
            connection.execute(reviews.insert(), prior)
    else:
        with service.repo.engine.begin() as connection:
            connection.execute(
                service.repo.suppression.insert().values(
                    external_id="live:1", username="alice", month="2025/03", deleted_at=1
                )
            )
    assert not await service.reviews(0, 10)
    (suppression,) = await service.suppressions(0, 10)
    await save_account(service, "bob")

    archive_path = "alice/games/2025/03"
    api.override[archive_path] = httpx.ReadTimeout("interrupted restore")
    with pytest.raises(ProviderError, match="timed out"):
        await service.restore_game("live:1")
    assert await service.suppressions(0, 10) == [suppression]
    assert not await service.reviews(0, 10)

    del api.override[archive_path]
    if decision == "skip":
        with service.repo.engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TRIGGER fail_suppression_removal BEFORE DELETE ON chess_com_suppression "
                "BEGIN SELECT RAISE(ABORT, 'simulated write failure'); END"
            )
        with pytest.raises(IntegrityError, match="simulated write failure"):
            await service.restore_game("live:1")
        assert await service.suppressions(0, 10) == [suppression]
        assert not await service.reviews(0, 10)
        with service.repo.engine.begin() as connection:
            connection.exec_driver_sql("DROP TRIGGER fail_suppression_removal")

    assert await service.restore_game("live:1") == "review"
    (reopened,) = await service.reviews(0, 10)
    assert reopened.id == review.id and reopened.candidates[0].game_id == candidate
    assert not await service.suppressions(0, 10)
    assert service.repo.games.find_by_source("chess_com", "live:1") is None
    assert (
        await service.decide(reopened.id, ReviewDecision(action="link", target_game_id=candidate))
        == candidate
    )
    assert service.repo.games.find_by_source("chess_com", "live:1") == candidate


@pytest.mark.anyio
async def test_restore_keeps_suppression_if_provider_id_is_already_in_use(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    api.months["alice"] = {"2025/03": [record(1, "2025-03-08")]}
    await run(service)
    saved = service.repo.games.find_by_source("chess_com", "live:1")
    assert saved is not None
    with service.repo.engine.begin() as connection:
        connection.execute(
            service.repo.suppression.insert().values(
                external_id="live:1", username="alice", month="2025/03", deleted_at=1
            )
        )
    api.months["alice"]["2025/03"] = [record(1, "2025-03-08", moves=("d4", "d5"))]
    with pytest.raises(Conflict, match="identifier already belongs"):
        await service.restore_game("live:1")
    assert len(await service.suppressions(0, 10)) == 1
    assert not await service.reviews(0, 10)
    assert service.repo.games.find_by_source("chess_com", "live:1") == saved


@pytest.mark.anyio
async def test_concurrent_job_and_restore_epoch_stop_stale_background_writes(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, _ = setup
    await save_account(service)
    api.months["alice"] = {"2025/03": [record(1, "2025-03-08")]}
    api.wait_path = "alice/games/2025/03"
    await service.start()
    await asyncio.wait_for(api.entered.wait(), 2)
    with pytest.raises(Conflict, match="already running"):
        await service.start()
    async with service.gate.enter(exclusive=True) as granted:
        assert granted
        service.invalidate()
    api.release.set()
    assert service.task
    await service.task
    assert total(service) == 0
    api.wait_path = None
    assert (await run(service)).progress.imported == 1


@pytest.mark.anyio
async def test_backup_restore_export_include_account_reviews_and_suppression(
    setup: tuple[ChessCom, PubAPI, Path],
) -> None:
    service, api, database = setup
    await save_account(service)
    needs_review = record(10, "2025-03-07")
    local_game(service, needs_review["pgn"].replace(f'[Link "{needs_review["url"]}"]\n', ""))
    api.months["alice"] = {"2025/03": [needs_review, record(11, "2025-03-08")]}
    await run(service)
    saved = service.repo.games.find_by_source("chess_com", "live:11")
    assert saved is not None
    await service.delete_game(saved)
    backups = BackupService(database)
    engine = service.repo.engine
    exported = backups.export(engine)
    assert exported["schema_revision"] == "0026_weakness_refresh"
    tables = exported["tables"]
    assert isinstance(tables, dict)
    for table in (
        "chess_com_account",
        "chess_com_archive",
        "chess_com_review",
        "chess_com_suppression",
    ):
        assert len(tables[table]) == 1
    archive = backups.create("manual")
    await save_account(service, "bob")
    staged = backups.prepare(backups.listed(archive.id), initialize)
    backups.restore(staged.token, engine)
    assert backups.export(engine)["tables"] == exported["tables"]


@pytest.mark.anyio
async def test_profile_rating_uses_current_rapid_without_changing_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = PubAPI()
    monkeypatch.setattr("backend.app.ChessComClient", api.client)
    app = create_app(tmp_path / "rating.db")
    endpoint = "/api/configuration/chess-com-rating"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        assert (await client.get(endpoint)).json() == {"username": None, "rating": None}
        assert not api.requests
        setup = payload()
        setup["profile"] = {
            "display_name": "Test Player",
            "chess_com_username": "Alice",
            "rating": 1400,
        }
        saved = await client.post("/api/configuration", json=setup, headers=HEADERS)
        assert saved.is_success
        api.override["alice/stats"] = httpx.Response(
            200,
            json={
                "chess_rapid": {"last": {"rating": 1500}, "best": {"rating": 1600}},
                "chess_blitz": {"last": {"rating": 1300}},
            },
        )
        assert (await client.get(endpoint)).json() == {"username": "Alice", "rating": 1500}
        api.override["alice/stats"] = httpx.Response(200, json={"chess_blitz": {}})
        assert (await client.get(endpoint)).json() == {"username": "Alice", "rating": None}
        api.override["alice/stats"] = httpx.Response(503)
        assert (await client.get(endpoint)).json() == {"username": "Alice", "rating": None}
        assert api.paths() == ["alice/stats"] * 3
        assert (await client.get("/api/configuration")).json()["configuration"] == saved.json()


@pytest.mark.anyio
async def test_loopback_routes_and_offline_startup_keep_training_available(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database = tmp_path / "api.db"
    api = PubAPI()
    monkeypatch.setattr("backend.app.ChessComClient", api.client)
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        assert (await client.get(API)).is_success and not api.requests
        assert (await client.post("/api/configuration", json=payload(), headers=HEADERS)).is_success
        assert (
            await client.put(f"{API}/account", json={"username": "alice"}, headers=HEADERS)
        ).status_code == 422
        invalid_origin = await client.put(
            f"{API}/account", json={"username": "alice", "confirmed": True}
        )
        assert invalid_origin.status_code == 403
        assert (
            await client.put(
                f"{API}/account", json={"username": "alice", "confirmed": True}, headers=HEADERS
            )
        ).is_success

    api.wait_path = "alice/games/archives"
    api.override[api.wait_path] = httpx.ConnectError("offline")
    restarted = create_app(database)
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(transport=ASGITransport(app=restarted), base_url=ORIGIN) as client,
    ):
        await asyncio.wait_for(api.entered.wait(), timeout=2)
        assert (await client.get("/api/health")).is_success
        assert (await client.get("/api/configuration")).is_success
        assert (await client.get("/api/planner/plans")).is_success
        assert (await client.post(f"{API}/sync", headers=HEADERS)).status_code == 409
        api.release.set()
        task = restarted.state.chess_com.task
        assert task is not None
        await task
        state = (await client.get(API)).json()["account"]["state"]
        assert state["status"] == "retry" and state["error"] and state["retry_at"]


@pytest.mark.anyio
async def test_migration_preserves_existing_pgn_and_creates_verified_backup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database = tmp_path / "old.db"
    engine = create_database_engine(database)
    migrate_database(engine, database, revision="0010_game_foundation")
    try:
        profile, _, _, _ = initialize(engine)
        profile.create(Configuration.model_validate(payload()))
        previous = PGNImport(GameStore(engine), profile)
        original = record(1, "2025-03-08")
        preview = build(previous, upload(original["pgn"]))
        entry = preview.files[0].games[0]
        previous.confirm(preview.token, confirm_game(entry))
        saved = previous.store.get(entry.entry_id)
        api = PubAPI()
        monkeypatch.setattr("backend.app.ChessComClient", api.client)
        app = create_app(database)
        async with app.router.lifespan_context(app):
            assert GameStore(engine).get(entry.entry_id) == saved
            assert not api.requests
            snapshot = pre_update_snapshot(tmp_path)
            with closing(sqlite3.connect(snapshot)) as connection:
                assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
                    "0010_game_foundation",
                )
                assert connection.execute("SELECT original_pgn FROM game_source").fetchone() == (
                    original["pgn"],
                )
    finally:
        engine.dispose()


@pytest.mark.anyio
async def test_real_restore_route_can_finish_while_a_provider_reply_is_pending(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = PubAPI()
    api.months["alice"] = {"2025/03": [record(1, "2025-03-08")]}
    api.wait_path = "alice/games/2025/03"
    monkeypatch.setattr("backend.app.ChessComClient", api.client)
    app = create_app(tmp_path / "restore.db")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        (
            await client.post("/api/configuration", json=payload(), headers=HEADERS)
        ).raise_for_status()
        configured = await client.put(
            f"{API}/account",
            headers=HEADERS,
            json={"username": "alice", "confirmed": True, "filters": {"startup": False}},
        )
        configured.raise_for_status()
        backup = (await client.post("/api/backups", headers=HEADERS)).raise_for_status().json()
        staged = (
            (await client.post(f"/api/backups/{backup['id']}/preview", headers=HEADERS))
            .raise_for_status()
            .json()
        )
        assert (await client.post(f"{API}/sync", headers=HEADERS)).status_code == 202
        await asyncio.wait_for(api.entered.wait(), 2)
        restored = await asyncio.wait_for(
            client.post("/api/backups/restore", json={"token": staged["token"]}, headers=HEADERS),
            4,
        )
        assert restored.status_code == 204
        api.release.set()
        task = app.state.chess_com.task
        assert task is not None
        await task
        state = (await client.get(API)).raise_for_status().json()["account"]["state"]
        assert state["status"] == "idle"
        tables = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
        assert not tables["game"] and not tables["chess_com_archive"]
