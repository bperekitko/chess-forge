import asyncio
import json
import sqlite3
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID, uuid4

import chess
import httpx
import pytest
from backup_helpers import pre_update_snapshot
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Connection, event, text
from test_chess_com import PubAPI
from test_chess_com import record as chess_com_record
from test_chess_com import save_account as save_chess_com
from test_configuration import HEADERS, ORIGIN, payload
from test_pgn_import import build, confirm_game, upload

from backend.app import create_app, initialize
from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine
from backend.database.migration import migrate_database
from backend.modules.backup.service import BackupService
from backend.modules.games.chess_com.repository import Repository as ChessComRepository
from backend.modules.games.chess_com.service import ChessCom
from backend.modules.games.lichess.client import NDJSON, LichessClient, Line, Player
from backend.modules.games.lichess.game import observe
from backend.modules.games.lichess.models import Account, Confirmation, Filters, State
from backend.modules.games.lichess.repository import Repository
from backend.modules.games.lichess.service import DAY_MS, HISTORY_WINDOW_MS, OVERLAP_MS, Lichess
from backend.modules.games.models import Color, Game
from backend.modules.games.online_models import ReviewDecision
from backend.modules.games.online_repository import Conflict
from backend.modules.games.online_runtime import ProviderError
from backend.modules.games.pgn_import import PGNImport
from backend.modules.games.store import GameStore
from backend.modules.profile.schema import Configuration

API = "/api/game-sources/lichess"
NOW = int(datetime(2025, 3, 20, tzinfo=UTC).timestamp()) * 1000
CREATED = NOW - 1000 * DAY_MS
BASE = NOW - 3 * DAY_MS


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def gid(number: int) -> str:
    return f"A{number:07d}"


def game(
    number: int,
    stamp: int = BASE,
    *,
    color: str = "white",
    speed: str = "rapid",
    rated: bool = True,
    custom: bool = False,
    clock: tuple[int, int] = (600, 5),
) -> dict[str, Any]:
    base, increment = clock
    identity = gid(number)
    url = f"https://lichess.org/game/{identity}"
    dt = datetime.fromtimestamp(stamp // 1000, UTC)
    white, black = (
        ("Alice", f"Other-{number}") if color == "white" else (f"Other-{number}", "Alice")
    )
    board = chess.Board()
    extra = ""
    if custom:
        board.turn = chess.BLACK
        extra = f'[Variant "From Position"]\n[SetUp "1"]\n[FEN "{board.fen()}"]\n'
    initial = board.fen()
    notation = ("e5", "e4") if custom else ("e4", "e5")
    for san in notation:
        last_move = board.push_san(san)
    played = "1... e5 2. e4 {[%clk 0:09:59]}" if custom else "1. e4 {[%clk 0:09:59]} e5"
    text = (
        f'[White "{white}"]\n[Black "{black}"]\n[Result "1-0"]\n'
        f'[Site "{url}"]\n[GameId "{identity}"]\n'
        f'[UTCDate "{dt:%Y.%m.%d}"]\n[UTCTime "{dt:%H:%M:%S}"]\n'
        f'[WhiteElo "1500"]\n[BlackElo "1600"]\n[TimeControl "{base}+{increment}"]\n'
        '[Opening "King\'s Pawn Game"]\n[ECO "C20"]\n'
        f"{extra}\n{played} 1-0\n"
    )
    out = {
        "id": identity,
        "createdAt": stamp,
        "lastMoveAt": stamp + 1000,
        "status": "resign",
        "winner": "white",
        "rated": rated,
        "speed": speed,
        "variant": "fromPosition" if custom else "standard",
        "players": {
            "white": {"user": {"id": white.lower(), "name": white}, "rating": 1500},
            "black": {"user": {"id": black.lower(), "name": black}, "rating": 1600},
        },
        "moves": " ".join(notation),
        "lastFen": board.fen(),
        "lastMove": last_move.uci(),
        "clock": {"initial": base, "increment": increment, "totalTime": base + 40 * increment},
        "opening": {"eco": "C20", "name": "King's Pawn Game", "ply": 2},
        "pgn": text,
    }
    if custom:
        out["initialFen"] = initial
    return out


class Export(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes], fixture: "APIStub") -> None:
        self.chunks = chunks
        self.fixture = fixture

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for index, chunk in enumerate(self.chunks):
            if index == self.fixture.wait_at:
                self.fixture.entered.set()
                await self.fixture.release.wait()
            if index == self.fixture.interrupt_at:
                raise httpx.RemoteProtocolError("unexpected disconnect")
            # Deliberately split every logical record across transport chunks.
            yield chunk[:7]
            yield chunk[7:]


class APIStub:
    def __init__(self) -> None:
        self.players: dict[str, dict[str, Any]] = {
            "alice": {"id": "alice", "username": "Alice", "createdAt": CREATED},
            "bob": {"id": "bob", "username": "Bob", "createdAt": CREATED + 5},
            "closed": {
                "id": "closed",
                "username": "Closed",
                "createdAt": CREATED,
                "disabled": True,
            },
        }
        self.records: dict[str, list[dict[str, Any] | bytes]] = {"alice": [], "bob": []}
        self.overrides: dict[str, httpx.Response | Exception] = {}
        self.requests: list[httpx.Request] = []
        self.wait_at: int | None = None
        self.interrupt_at: int | None = None
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    def client(self) -> LichessClient:
        return LichessClient(transport=httpx.MockTransport(self.dispatch))

    async def dispatch(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.host == "lichess.org" and request.url.scheme == "https"
        assert (
            not request.headers.get("authorization")
            and request.headers["accept-encoding"] == "identity"
        )
        path = request.url.path
        if path in self.overrides:
            result = self.overrides[path]
            if isinstance(result, Exception):
                raise result
            return result
        name = path.rsplit("/", 1)[-1]
        if path.startswith("/api/user/"):
            return (
                httpx.Response(200, json=self.players[name])
                if name in self.players
                else httpx.Response(404)
            )
        if path.startswith("/game/export/"):
            for records in self.records.values():
                for raw in records:
                    if isinstance(raw, dict) and raw.get("id") == name:
                        return httpx.Response(200, json=raw)
            return httpx.Response(404)
        assert path.startswith("/api/games/user/") and request.headers["accept"] == NDJSON
        params = request.url.params
        assert params["pgnInJson"] == "true" and params["clocks"] == "true"
        assert params["ongoing"] == "false" and params["finished"] == "true"
        records = self.records.get(name, [])
        lower = int(params.get("since", "0"))
        upper = int(params["until"])
        eligible = [
            raw
            for raw in records
            if isinstance(raw, dict)
            and lower < raw.get("createdAt", lower + 1) < upper
            and ("rated" not in params or raw.get("rated") == (params["rated"] == "true"))
        ]
        eligible.sort(
            key=lambda raw: raw.get("createdAt", lower + 1), reverse=params["sort"] == "dateDesc"
        )
        lines = [b"\n", *(json.dumps(raw).encode() + b"\n" for raw in eligible)]
        lines.extend(raw for raw in records if isinstance(raw, bytes))
        return httpx.Response(200, headers={"Content-Type": NDJSON}, stream=Export(lines, self))

    def streams(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path.startswith("/api/games/user/")]


@pytest.fixture
async def setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[Lichess, APIStub, Path]]:
    monkeypatch.setattr("backend.modules.games.lichess.service.time_ns", lambda: NOW * 1_000_000)
    db = tmp_path / "lichess.db"
    engine = create_database_engine(db)
    migrate_database(engine, db)
    profiles, *_ = initialize(engine)
    profiles.create(Configuration.model_validate(payload()))
    stub = APIStub()
    service = Lichess(Repository(GameStore(engine), profiles), stub.client(), RestoreGate())
    try:
        yield service, stub, db
    finally:
        if service.task:
            service.task.cancel()
            await asyncio.gather(service.task, return_exceptions=True)
        await service.client.close()
        engine.dispose()


async def confirm(service: Lichess, name: str = "alice", **kwargs: Any) -> Account:
    return await service.configure(
        Confirmation(username=name, confirmed=True, filters=Filters(**kwargs))
    )


async def run(service: Lichess) -> State:
    await service.start()
    assert service.task
    await asyncio.wait_for(service.task, 10)
    account = (await service.status()).account
    assert account is not None
    return account.state


def saved(service: Lichess, identity: str) -> Game | None:
    game_id = service.repo.games.find_by_source("lichess", identity)
    return service.repo.games.get(game_id) if game_id else None


def local_game(service: Lichess, text: str, *, color: Color = "white") -> UUID:
    importer = PGNImport(service.repo.games, service.repo.profiles)
    preview = build(importer, upload(text))
    entry = preview.files[0].games[0]
    importer.confirm(preview.token, confirm_game(entry, color))
    return entry.entry_id


@pytest.mark.anyio
async def test_default_latest_100_and_case_sensitive_ids(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    account = await confirm(service, "Alice")
    assert account.filters == Filters()
    records = [game(i, BASE + i) for i in range(1, 103)]
    records.extend([game(103, BASE + 103, speed="blitz"), game(104, BASE + 104, rated=False)])
    upper, lower = game(105, BASE + 105), game(106, BASE + 105)
    lower["id"] = lower["id"].lower()
    lower["pgn"] = lower["pgn"].replace(gid(106), lower["id"])
    upper["id"] = gid(106)
    upper["pgn"] = upper["pgn"].replace(gid(105), upper["id"])
    records.extend([lower, upper])
    api.records["alice"] = [*records]
    state = await run(service)
    assert state.status == "completed" and state.progress.imported == 100
    assert saved(service, gid(4)) is None and saved(service, gid(5)) is not None
    assert saved(service, gid(106)) is not None and saved(service, gid(106).lower()) is not None
    assert saved(service, gid(103)) is None and saved(service, gid(104)) is None
    assert api.streams()[0].url.params["sort"] == "dateDesc"


@pytest.mark.anyio
async def test_rapid_sync_imports_increment_and_no_increment_games(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service)
    clocks = [(600, 0), (600, 5), (900, 5), (900, 10)]
    api.records["alice"] = [
        *(game(index, BASE + index, clock=clock) for index, clock in enumerate(clocks, 1)),
        game(5, BASE + 5, speed="classical", clock=(1800, 0)),
    ]

    state = await run(service)

    assert state.progress.imported == len(clocks)
    assert state.progress.malformed == 0
    for index, (base, increment) in enumerate(clocks, 1):
        stored = saved(service, gid(index))
        assert stored is not None
        assert (stored.time_class, stored.initial_clock_ms, stored.increment_ms) == (
            "rapid",
            base * 1000,
            increment * 1000,
        )
    assert saved(service, gid(5)) is None


@pytest.mark.anyio
async def test_filters_and_incremental_overlap_boundaries(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(
        service, count=3, rating="unrated", time_class="classical", since=date(2025, 3, 16)
    )
    api.records["alice"] = [
        game(1, BASE, speed="classical", rated=False, custom=True, color="black"),
        game(2, BASE, speed="classical", rated=True),
        game(3, BASE - 2 * DAY_MS, speed="classical", rated=False),
        game(4, BASE + 1, speed="blitz", rated=False),
    ]
    state = await run(service)
    assert state.progress.imported == 1 and state.watermark_ms == NOW
    original = saved(service, gid(1))
    assert original is not None and original.user_color == "black"
    api.records["alice"].extend(
        [
            game(5, BASE + 1, speed="classical", rated=False),
            game(6, BASE + 1, speed="classical", rated=False),
            game(7, NOW, speed="classical", rated=False),
        ]
    )
    state = await run(service)
    query = api.streams()[-1].url.params
    assert query["sort"] == "dateAsc"
    assert int(query["since"]) == max(NOW - OVERLAP_MS, BASE - DAY_MS) - 1
    assert int(query["until"]) == NOW + 1
    assert state.progress.imported == 3 and state.progress.duplicate == 1
    assert (await run(service)).progress.imported == 0
    assert saved(service, gid(1)) == original


@pytest.mark.anyio
async def test_history_rotates_and_picks_up_late_correspondence_within_initial_floor(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service, count=2, time_class="correspondence", since=date(2025, 1, 1))
    first = NOW - 65 * DAY_MS
    api.records["alice"] = [
        game(1, BASE, speed="correspondence"),
        game(2, first, speed="correspondence"),
    ]
    assert (await run(service)).initial_floor_ms == first
    # The newer historical window is visited before either late game becomes public.
    initial_requests = len(api.streams())
    state = await run(service)
    frontier = NOW - OVERLAP_MS - HISTORY_WINDOW_MS
    assert state.history_before_ms == frontier
    assert len(api.streams()) == initial_requests + 2
    assert int(api.streams()[-1].url.params["since"]) == frontier - 1
    assert int(api.streams()[-1].url.params["until"]) == NOW - OVERLAP_MS

    late_older = game(3, NOW - 50 * DAY_MS, speed="correspondence")
    late_newer = game(4, NOW - 14 * DAY_MS, speed="correspondence")
    for record in (late_older, late_newer):
        record["lastMoveAt"] = NOW - 10
    api.records["alice"].extend(
        [
            late_older,
            late_newer,
            game(5, first - 1, speed="correspondence"),
            game(6, NOW - 48 * DAY_MS, speed="blitz"),
            game(7, NOW - 48 * DAY_MS, speed="correspondence", rated=False),
        ]
    )
    state = await run(service)
    assert state.history_before_ms is None and state.progress.imported == 1
    assert int(api.streams()[-1].url.params["since"]) == first - 1
    assert int(api.streams()[-1].url.params["until"]) == frontier
    assert saved(service, gid(3)) is not None and saved(service, gid(4)) is None
    assert all(saved(service, gid(i)) is None for i in (5, 6, 7))

    assert (await run(service)).progress.imported == 1
    assert saved(service, gid(4)) is not None
    assert (await run(service)).progress.imported == 0


@pytest.mark.anyio
async def test_interrupted_historical_window_resumes_at_inclusive_tie(
    setup: tuple[Lichess, APIStub, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service, api, _ = setup
    wall = NOW // 1000
    monkeypatch.setattr("backend.modules.games.lichess.service.BATCH_SIZE", 1)
    monkeypatch.setattr("backend.modules.games.lichess.service.time", lambda: wall)
    await confirm(service, time_class="correspondence")
    await run(service)
    stamp = NOW - 15 * DAY_MS
    api.records["alice"] = [game(i, stamp, speed="correspondence") for i in (1, 2)]
    api.interrupt_at = 2
    state = await run(service)
    assert state.status == "retry"
    assert state.watermark_ms == NOW and state.cursor_ms is None
    assert state.history_before_ms == NOW - OVERLAP_MS and state.history_cursor_ms == stamp
    assert saved(service, gid(1)) is not None and saved(service, gid(2)) is None
    assert state.retry_at is not None
    wall = state.retry_at
    api.interrupt_at = None
    api.records["alice"].reverse()

    state = await run(service)
    assert state.status == "completed" and state.progress.imported == 2
    assert state.history_cursor_ms is None and saved(service, gid(2)) is not None
    assert int(api.streams()[-1].url.params["until"]) == NOW - OVERLAP_MS
    assert int(api.streams()[-1].url.params["since"]) == stamp - 1


@pytest.mark.anyio
@pytest.mark.parametrize("partial", [False, True])
async def test_interrupted_stream_resumes_inclusively_at_committed_ties(
    setup: tuple[Lichess, APIStub, Path], monkeypatch: pytest.MonkeyPatch, partial: bool
) -> None:
    service, api, _ = setup
    monkeypatch.setattr("backend.modules.games.lichess.service.BATCH_SIZE", 1)
    wall = int(NOW / 1000)
    monkeypatch.setattr("backend.modules.games.lichess.service.time", lambda: wall)
    await confirm(service)
    assert (await run(service)).watermark_ms == NOW
    records = [game(1, BASE), game(2, BASE), game(3, BASE + 1)]
    api.records["alice"] = [records[0], b'{"id":'] if partial else [*records]
    api.interrupt_at = None if partial else 2
    state = await run(service)
    assert state.status == "retry" and state.watermark_ms == NOW and state.cursor_ms == BASE
    assert saved(service, gid(1)) is not None and saved(service, gid(2)) is None
    assert state.retry_at is not None
    with pytest.raises(Conflict, match="retry time"):
        await service.start()
    api.interrupt_at = None
    api.records["alice"] = list(reversed(records))
    wall = state.retry_at
    state = await run(service)
    assert state.status == "completed" and state.progress.imported == 3
    assert int(api.streams()[-2].url.params["since"]) == BASE - 1
    assert all(saved(service, gid(i)) is not None for i in range(1, 4))


@pytest.mark.anyio
async def test_interrupted_initial_preserves_unique_quota_across_tied_timestamps(
    setup: tuple[Lichess, APIStub, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    service, api, _ = setup
    monkeypatch.setattr("backend.modules.games.lichess.service.BATCH_SIZE", 1)
    wall = NOW // 1000
    monkeypatch.setattr("backend.modules.games.lichess.service.time", lambda: wall)
    await confirm(service, count=2)
    api.records["alice"] = [game(1), game(2), game(3, BASE - 1)]
    api.interrupt_at = 2
    state = await run(service)
    assert state.status == "retry" and state.selected_ids == [gid(1)]
    assert state.retry_at is not None
    api.interrupt_at = None
    api.records["alice"].reverse()
    wall = state.retry_at
    state = await run(service)
    assert state.status == "completed" and state.progress.imported == 2
    assert saved(service, gid(3)) is None


@pytest.mark.anyio
async def test_account_reassignment_and_changes_during_active_stream(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    for name in ("missing", "closed"):
        with pytest.raises(ProviderError, match="unavailable|closed"):
            await confirm(service, name)
    initial = await confirm(service)
    api.records["alice"] = [game(1)]
    assert (await run(service)).progress.imported == 1
    api.players["alice"]["createdAt"] += 1
    assert (await run(service)).status == "reconfirmation_required"
    assert len(api.streams()) == 1
    assert (await service.filters(Filters(count=50))).state.status == "reconfirmation_required"
    with pytest.raises(Conflict, match="Confirm the account again"):
        await service.start()
    reconfirmed = await confirm(service)
    assert reconfirmed.generation != initial.generation and reconfirmed.created_at_ms == CREATED + 1

    api.records["alice"] = [game(2)]
    api.wait_at = 1
    await service.start()
    await asyncio.wait_for(api.entered.wait(), 2)
    with pytest.raises(Conflict, match="already running"):
        await service.start()
    switched = await asyncio.wait_for(confirm(service, "bob"), 2)
    assert switched.username == "bob" and switched.state.status == "idle"
    assert saved(service, gid(1)) is not None and saved(service, gid(2)) is None

    # An occurrence seen from the other account's side preserves the earlier playing color.
    api.wait_at = None
    rebased = game(1)
    rebased["players"]["black"]["user"] = {"name": "Bob", "id": "bob"}
    rebased["pgn"] = rebased["pgn"].replace('Black "Other-1"', 'Black "Bob"')
    api.records["bob"] = [rebased]
    assert (await run(service)).progress.review == 1
    (review,) = await service.reviews(0, 10)
    existing = saved(service, gid(1))
    assert review.reason == "provider_conflict" and existing and existing.user_color == "white"


@pytest.mark.anyio
async def test_rate_limit_timeouts_and_request_validation(
    setup: tuple[Lichess, APIStub, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    service, api, _ = setup
    wall = NOW // 1000
    monkeypatch.setattr("backend.modules.games.lichess.client.time", lambda: wall)
    monkeypatch.setattr("backend.modules.games.lichess.service.time", lambda: wall)
    await confirm(service)
    api.overrides["/api/games/user/alice"] = httpx.Response(429, headers={"Retry-After": "5"})
    state = await run(service)
    assert state.status == "retry" and state.retry_at == wall + 60
    with pytest.raises(ProviderError) as error:
        await service.client.player("bob")
    assert error.value.retry_after == state.retry_at
    wall += 60
    api.overrides["/api/user/alice"] = httpx.ReadTimeout("offline")
    state = await run(service)
    assert state.status == "retry" and "timed out" in (state.error or "")
    assert len(api.streams()) == 1
    assert state.retry_at is not None
    wall = state.retry_at
    del api.overrides["/api/user/alice"]
    api.overrides["/api/games/user/alice"] = httpx.Response(
        302, headers={"Location": "http://localhost"}
    )
    assert (await run(service)).status == "failed"
    with pytest.raises(ValueError, match="Invalid Lichess"):
        await service.client.game("a/b")


def test_clock_alignment_and_missing_observations() -> None:
    profile = uuid4()
    player = Player("alice", "alice", CREATED)
    filters = Filters(time_class=None, rating="any")
    custom = game(1, custom=True, color="black")
    custom["clocks"] = [59925, 58463, 0]
    item = observe(Line(1, custom), profile, player, filters)
    assert item.error is None and item.game is not None
    assert item.game.user_color == "black"
    assert item.game.moves[0].san == "e5" and item.game.moves[0].uci == "e7e5"
    assert [move.clock_remaining_ms for move in item.game.moves] == [599250, 584630]
    assert item.game.started_at_ms == BASE and item.game.ended_at_ms is None

    del custom["clocks"]
    missing = observe(Line(1, custom), profile, player, filters).game
    assert missing is not None and all(move.clock_remaining_ms is None for move in missing.moves)
    standard = game(2)
    standard["clocks"] = [59925, None]
    mapped = observe(Line(1, standard), profile, player, filters).game
    assert mapped is not None
    assert [move.clock_remaining_ms for move in mapped.moves] == [599250, None]
    del standard["clocks"]
    fallback = observe(Line(1, standard), profile, player, filters).game
    assert fallback is not None
    assert [move.clock_remaining_ms for move in fallback.moves] == [599000, None]


@pytest.mark.anyio
async def test_clock_conflict_keeps_both_sources_and_only_clears_affected_ply(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service)
    conflict, missing = game(1), game(2)
    conflict["clocks"] = [58225, 57831]
    missing["clocks"] = [None, 57831]
    api.records["alice"] = [conflict, missing]
    status = await run(service)
    contested, partial = saved(service, gid(1)), saved(service, gid(2))
    assert contested is not None and partial is not None
    assert [move.clock_remaining_ms for move in contested.moves] == [None, 578310]
    assert [move.clock_remaining_ms for move in partial.moves] == [599000, 578310]
    assert contested.primary_source.original_pgn == conflict["pgn"]
    metadata = contested.primary_source.source_metadata
    assert metadata is not None
    original = metadata["provider"]
    assert isinstance(original, dict) and original["clocks"] == conflict["clocks"]
    (warning,) = status.progress.record_warnings
    assert warning.external_id == gid(1) and "disagree at ply 1" in warning.reason


def test_black_start_uses_agreeing_anchor_despite_later_clock_conflict() -> None:
    custom = game(1, custom=True, color="black")
    custom["clocks"] = [59925, 58463, 58000]
    custom["pgn"] = custom["pgn"].replace("} 1-0", "} 2... Nf6 {[%clk 0:09:10]} 1-0")
    custom["moves"] += " Nf6"
    board = chess.Board(custom["lastFen"])
    custom["lastMove"] = board.push_san("Nf6").uci()
    custom["lastFen"] = board.fen()
    item = observe(Line(1, custom), uuid4(), Player("alice", "alice", CREATED), Filters())
    assert item.error is None and item.game is not None
    assert [move.clock_remaining_ms for move in item.game.moves] == [599250, None, 580000]
    metadata = item.game.primary_source.source_metadata
    assert metadata is not None and metadata["warnings"] == [
        "Lichess NDJSON and PGN clocks disagree at ply 2."
    ]


@pytest.mark.anyio
async def test_individual_malformed_and_unsupported_records(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service)
    bad_san, bad_fen, bad_rating, bad_result, variant, aborted, bad_termination = [
        game(i) for i in range(2, 9)
    ]
    bad_san["pgn"] = bad_san["pgn"].replace("e5 1-0", "e4 1-0")
    bad_fen["lastFen"] = chess.STARTING_FEN
    bad_rating["players"]["white"]["rating"] = 1600
    bad_result["winner"] = "black"
    variant["variant"] = "chess960"
    aborted["status"] = "aborted"
    bad_termination["pgn"] = '[Termination "Time forfeit"]\n' + bad_termination["pgn"]
    api.records["alice"] = [
        game(1),
        bad_san,
        bad_fen,
        bad_rating,
        bad_result,
        variant,
        aborted,
        bad_termination,
        b"not-json\n",
    ]
    progress = (await run(service)).progress
    assert (progress.imported, progress.malformed, progress.unsupported) == (1, 6, 2)
    assert {error.external_id for error in progress.errors} == {gid(i) for i in range(2, 9)} | {
        None
    }


@pytest.mark.anyio
async def test_exact_independent_links_and_conflicting_evidence(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service)
    linked = game(1, BASE + 317)
    ambiguous = game(2)
    different_color = game(3)
    metadata = game(4)
    one = local_game(service, linked["pgn"])
    two = local_game(service, ambiguous["pgn"].replace("[Site", "[OtherSite"))
    three = local_game(service, different_color["pgn"], color="black")
    four = local_game(service, metadata["pgn"].replace("1500", "1490"))
    service.repo.games.set_notes(one, "Keep")
    service.repo.games.set_diagnostic_inclusion(one, included=False)
    api.records["alice"] = [linked, ambiguous, different_color, metadata]
    state = await run(service)
    assert state.progress.linked == 1 and state.progress.review == 3
    linked_game = saved(service, gid(1))
    assert linked_game and linked_game.id == one
    queued = {item.external_id: item for item in await service.reviews(0, 10)}
    assert queued[gid(2)].reason == "ambiguous"
    assert queued[gid(3)].candidates[0].blockers == ["user_color"]
    assert queued[gid(4)].candidates[0].metadata_conflicts == ["white_rating"]
    with pytest.raises(Conflict, match="compatible identity and color"):
        await service.decide(queued[gid(3)].id, ReviewDecision(action="link", target_game_id=three))
    separate = await service.decide(queued[gid(3)].id, ReviewDecision(action="keep_separate"))
    assert separate != three
    assert (
        await service.decide(queued[gid(2)].id, ReviewDecision(action="link", target_game_id=two))
        == two
    )
    assert (
        await service.decide(queued[gid(4)].id, ReviewDecision(action="link", target_game_id=four))
        == four
    )
    metadata_game = saved(service, gid(4))
    assert metadata_game and metadata_game.white_rating == 1490

    linked["winner"] = "black"
    assert (await run(service)).progress.review == 1
    (conflict,) = await service.reviews(0, 10)
    assert conflict.reason == "provider_conflict"
    await service.decide(conflict.id, ReviewDecision(action="skip"))
    assert not await service.reviews(0, 10)
    preserved = saved(service, gid(1))
    assert preserved is not None and preserved.result == "1-0"
    assert preserved.notes == "Keep" and not preserved.included_in_diagnostics


@pytest.mark.anyio
async def test_simultaneous_provider_writes_and_atomic_multi_source_suppression(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    pubapi = PubAPI()
    chess_com = ChessCom(
        ChessComRepository(service.repo.games, service.repo.profiles), pubapi.client(), service.gate
    )
    await confirm(service)
    await save_chess_com(chess_com)
    original = game(1)
    online = chess_com_record(1, "2025-03-17", owner="alice", opponent="Other-1", clock="600+5")
    # Independent URLs from both providers already exist in the original local PGN.
    chess_url = online["url"]
    local_pgn = (
        original["pgn"]
        .replace("[GameId", f'[Link "{chess_url}"]\n[GameId')
        .replace("[%clk 0:09:59]", "[%clk 0:09:59] [%emt 0:00:02.500]")
    )
    identity = local_game(service, local_pgn)
    store = service.repo.games
    assert store.set_notes(identity, "Retain the annotated source.")
    assert store.set_diagnostic_inclusion(identity, included=False)
    canonical = store.get(identity)
    assert canonical is not None
    api.records["alice"] = [original]
    pubapi.months["alice"] = {"2025/03": [online]}
    try:
        await asyncio.gather(service.start(), chess_com.start())
        assert service.task and chess_com.task
        await asyncio.gather(service.task, chess_com.task)
        result = saved(service, gid(1))
        assert result and result.id == identity
        assert service.repo.games.find_by_source("chess_com", "live:1") == identity
        assert result.model_dump(exclude={"additional_sources"}) == canonical.model_dump(
            exclude={"additional_sources"}
        )
        assert result.user_color == "white" and result.time_control == "600+5"
        assert result.started_at_ms == BASE and result.ended_at_ms is None
        assert (result.white_rating, result.black_rating) == (1500, 1600)
        assert result.primary_source.original_pgn.strip() == local_pgn.strip()
        evidence = {source.provider: source for source in result.additional_sources}
        assert evidence["chess_com"].original_pgn == online["pgn"]
        assert evidence["lichess"].original_pgn == original["pgn"]
        assert all(source.source_metadata for source in evidence.values())
        board = chess.Board(result.initial_fen)
        for move in result.moves:
            legal = board.parse_uci(move.uci)
            assert board.san(legal) == move.san
            board.push(legal)
            assert board.fen(en_passant="fen") == move.fen_after
        assert [(move.clock_remaining_ms, move.elapsed_ms) for move in result.moves] == [
            (599_000, 2500),
            (None, None),
        ]
        await service.delete_game(identity)
        assert [x.external_id for x in await chess_com.suppressions(0, 10)] == ["live:1"]
        assert [x.external_id for x in await service.suppressions(0, 10)] == [gid(1)]
        assert (await run(service)).progress.suppressed == 1
        await confirm(service, "bob")
        assert await service.restore_game(gid(1)) == "imported"
        assert not await service.suppressions(0, 10)
        assert [x.external_id for x in await chess_com.suppressions(0, 10)] == ["live:1"]
        with store.engine.connect() as connection:
            assert connection.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            assert connection.execute(text("PRAGMA foreign_key_check")).first() is None
    finally:
        await chess_com.client.close()


@pytest.mark.anyio
async def test_restore_reopens_skipped_review_and_keeps_suppression_on_failure(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    await confirm(service)
    record = game(1)
    existing = local_game(service, record["pgn"].replace("[Site", "[OtherSite"))
    api.records["alice"] = [record]
    assert (await run(service)).progress.review == 1
    (review,) = await service.reviews(0, 10)
    await service.decide(review.id, ReviewDecision(action="skip"))
    # Simulate the independent records coexisting in a recovered snapshot.
    with service.repo.engine.begin() as connection:
        connection.execute(
            service.repo.suppression.insert().values(
                external_id=gid(1),
                username="alice",
                player_id="alice",
                account_created_at_ms=CREATED,
                deleted_at=1,
            )
        )
    api.overrides[f"/game/export/{gid(1)}"] = httpx.ReadTimeout("offline")
    with pytest.raises(ProviderError):
        await service.restore_game(gid(1))
    assert len(await service.suppressions(0, 10)) == 1
    assert not await service.reviews(0, 10)
    del api.overrides[f"/game/export/{gid(1)}"]
    assert await service.restore_game(gid(1)) == "review"
    (reopened,) = await service.reviews(0, 10)
    assert reopened.id == review.id and not await service.suppressions(0, 10)
    assert (
        await service.decide(reopened.id, ReviewDecision(action="link", target_game_id=existing))
        == existing
    )


@pytest.mark.anyio
async def test_old_schema_migration_and_full_backup_export(tmp_path: Path) -> None:
    db = tmp_path / "migration.db"
    engine = create_database_engine(db)
    migrate_database(engine, db, revision="0011_chess_com")
    profiles, *_ = initialize(engine)
    profiles.create(Configuration.model_validate(payload()))
    pubapi = PubAPI()
    pubapi.months["alice"] = {"2025/03": [chess_com_record(1, "2025-03-02")]}
    games = GameStore(engine)
    chess_com = ChessCom(ChessComRepository(games, profiles), pubapi.client(), RestoreGate())
    try:
        await save_chess_com(chess_com)
        await chess_com.start()
        assert chess_com.task
        await asyncio.wait_for(chess_com.task, 5)
        assert games.find_by_source("chess_com", "live:1") is not None
    finally:
        await chess_com.client.close()
    backups = BackupService(db)
    previous = backups.export(engine)
    migrate_database(engine, db, before_upgrade=lambda: backups.create("pre-update"))
    assert pre_update_snapshot(tmp_path).is_file()
    backup = backups.create("manual")
    service = Lichess(Repository(GameStore(engine), profiles), APIStub().client(), RestoreGate())
    try:
        updated = backups.export(engine)
        assert updated["schema_revision"] == "0022_analytics_revision"
        old_tables, new_tables = previous["tables"], updated["tables"]
        assert isinstance(old_tables, dict) and isinstance(new_tables, dict)
        for table, rows in old_tables.items():
            assert new_tables[table] == rows
        await confirm(service)
        with_account = backups.export(engine)["tables"]
        assert isinstance(with_account, dict) and with_account["lichess_account"]
        staged = backups.prepare(backups.listed(backup.id), initialize)
        backups.restore(staged.token, engine)
        assert (await service.status()).account is None
        assert backups.export(engine)["tables"] == updated["tables"]
    finally:
        await service.client.close()
        backups.close()
        engine.dispose()


@pytest.mark.anyio
async def test_restore_invalidates_both_provider_streams_and_offline_training(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api, pubapi = APIStub(), PubAPI()
    monkeypatch.setattr("backend.app.LichessClient", api.client)
    monkeypatch.setattr("backend.app.ChessComClient", pubapi.client)
    database = tmp_path / "restore.db"
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        assert (await client.post("/api/configuration", json=payload())).is_success
        for value in (False, 1):
            assert (
                await client.put(f"{API}/account", json={"username": "alice", "confirmed": value})
            ).status_code == 422
        assert (
            await client.put(f"{API}/account", json={"username": "alice", "confirmed": True})
        ).is_success
        assert (
            await client.put(
                "/api/game-sources/chess-com/account", json={"username": "alice", "confirmed": True}
            )
        ).is_success
        backup = await client.post("/api/backups", json={})
        assert backup.status_code == 201
        token = await client.post(f"/api/backups/{backup.json()['id']}/preview")
        assert token.is_success
        api.records["alice"] = [game(1)]
        api.wait_at = 1
        pubapi.months["alice"] = {"2025/03": [chess_com_record(1, "2025-03-02")]}
        pubapi.wait_path = "alice/games/2025/03"
        assert (await client.post(f"{API}/sync")).status_code == 202
        assert (await client.post("/api/game-sources/chess-com/sync")).status_code == 202
        await asyncio.wait_for(asyncio.gather(api.entered.wait(), pubapi.entered.wait()), 5)
        assert (await client.get("/api/planner/calendar/dashboard")).is_success
        local_id = local_game(app.state.lichess, game(9)["pgn"])
        concurrent_backup = (await client.post("/api/backups", json={})).raise_for_status().json()
        committed = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
        assert [row["id"] for row in committed["game"]] == [local_id.hex]
        assert committed["chess_com_account"][0]["state"]["status"] == "running"
        assert committed["lichess_account"][0]["state"]["status"] == "running"
        restored = await client.post("/api/backups/restore", json={"token": token.json()["token"]})
        assert restored.is_success
        api.release.set()
        pubapi.release.set()
        await asyncio.gather(app.state.lichess.task, app.state.chess_com.task)
        assert saved(app.state.lichess, gid(1)) is None
        assert app.state.chess_com.repo.games.find_by_source("chess_com", "live:1") is None
        assert app.state.lichess.repo.games.get(local_id) is None
        concurrent_preview = (
            (await client.post(f"/api/backups/{concurrent_backup['id']}/preview"))
            .raise_for_status()
            .json()
        )
        (
            await client.post("/api/backups/restore", json={"token": concurrent_preview["token"]})
        ).raise_for_status()
        snapshot = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
        assert snapshot == committed


@pytest.mark.anyio
async def test_live_snapshot_preserves_review_suppression_provenance_and_training(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, database = setup
    backups = BackupService(database)
    engine = service.repo.engine
    try:
        baseline = backups.export(engine)["tables"]
        assert isinstance(baseline, dict)
        await confirm(service)
        first, second, third = [game(i) for i in range(1, 4)]
        local_game(service, second["pgn"].replace("[Site", "[OtherSite"))
        api.records["alice"] = [first, second, third]
        assert (await run(service)).progress.review == 1
        removed = saved(service, gid(3))
        assert removed is not None
        await service.delete_game(removed.id)
        committed = backups.export(engine)["tables"]
        assert isinstance(committed, dict)
        for key in ("lichess_account", "lichess_review", "lichess_suppression"):
            assert len(committed[key]) == 1
        assert baseline["analytics_revision"] == [{"game_id": "", "revision": 0}]
        revisions = {row["game_id"]: row["revision"] for row in committed["analytics_revision"]}
        assert set(revisions) == {"", *(row["id"] for row in committed["game"])}
        assert removed.id.hex not in revisions
        assert all(0 < revision <= revisions[""] for key, revision in revisions.items() if key)
        for key, rows in baseline.items():
            if key != "analytics_revision" and not key.startswith(("game", "lichess", "chess_com")):
                assert committed[key] == rows
        snapshot = backups.create("manual")
        await confirm(service, "bob")
        (review,) = await service.reviews(0, 10)
        await service.decide(review.id, ReviewDecision(action="skip"))
        staged = backups.prepare(backups.listed(snapshot.id), initialize)
        backups.restore(staged.token, engine)
        assert backups.export(engine)["tables"] == committed
        restored = saved(service, gid(1))
        assert restored is not None and restored.primary_source.original_pgn == first["pgn"]
    finally:
        backups.close()


@pytest.mark.anyio
async def test_startup_offline_keeps_training_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    available = APIStub()
    database = tmp_path / "offline.db"
    monkeypatch.setattr("backend.app.LichessClient", available.client)
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        (await client.post("/api/configuration", json=payload())).raise_for_status()
        (
            await client.put(f"{API}/account", json={"username": "alice", "confirmed": True})
        ).raise_for_status()

    contacted = asyncio.Event()

    async def offline(_request: httpx.Request) -> httpx.Response:
        contacted.set()
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(
        "backend.app.LichessClient",
        lambda: LichessClient(transport=httpx.MockTransport(offline)),
    )
    restarted = create_app(database)
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(
            transport=ASGITransport(app=restarted), base_url=ORIGIN, headers=HEADERS
        ) as client,
    ):
        await asyncio.wait_for(contacted.wait(), 2)
        assert (await client.get("/api/planner/calendar/dashboard")).is_success
        await asyncio.wait_for(restarted.state.lichess.task, 2)
        state = (await client.get(API)).raise_for_status().json()["account"]["state"]
        assert state["status"] == "retry"
        assert state["progress"]["imported"] == 0


@pytest.mark.anyio
async def test_ndjson_reports_oversize_utf8_and_nonfinite_records(
    setup: tuple[Lichess, APIStub, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    service, api, _ = setup
    monkeypatch.setattr("backend.modules.games.lichess.client.MAX_LINE_BYTES", 2000)
    await confirm(service)
    api.records["alice"] = [
        game(1),
        b"x" * 2100 + b"\n",
        b'{"value":"\xff"}\n',
        b'{"value":1e999}\n',
    ]
    state = await run(service)
    assert state.status == "completed"
    assert state.progress.imported == 1 and state.progress.malformed == 3
    assert "size" in state.progress.errors[0].reason


@pytest.mark.anyio
async def test_date_range_includes_both_utc_day_endpoints(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, api, _ = setup
    day = date(2025, 3, 17)
    await confirm(service, since=day, until=day)
    api.records["alice"] = [
        game(1, BASE - 1),
        game(2, BASE),
        game(3, BASE + DAY_MS - 1),
        game(4, BASE + DAY_MS),
    ]
    assert (await run(service)).progress.imported == 2
    assert saved(service, gid(2)) and saved(service, gid(3))
    assert saved(service, gid(1)) is None and saved(service, gid(4)) is None
    assert api.streams()[-1].url.params["until"] == str(BASE + DAY_MS)


@pytest.mark.anyio
async def test_online_writer_waits_for_pgn_confirmation_without_exhausting_sqlite_timeout(
    setup: tuple[Lichess, APIStub, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    service, api, _ = setup
    await confirm(service)
    store = service.repo.games
    _, _, _, sessions = initialize(store.engine)
    importer = PGNImport(store, service.repo.profiles)
    preview = build(importer, upload(game(9)["pgn"]))
    (entry,) = preview.files[0].games
    api.records["alice"] = [game(1)]
    loop = asyncio.get_running_loop()
    pgn_writing, online_writing = asyncio.Event(), asyncio.Event()
    release = Event()
    apply = importer._apply
    transaction = service._transaction

    @event.listens_for(store.engine, "checkout")
    def short_timeout(connection: sqlite3.Connection, *_args: Any) -> None:
        connection.execute("PRAGMA busy_timeout = 10").close()

    def hold_pgn(*args: Any, **kwargs: Any) -> Any:
        loop.call_soon_threadsafe(pgn_writing.set)
        assert release.wait(5)
        return apply(*args, **kwargs)

    def track_online(*args: Any, **kwargs: Any) -> Any:
        if args[1]:
            loop.call_soon_threadsafe(online_writing.set)
        return transaction(*args, **kwargs)

    monkeypatch.setattr(importer, "_apply", hold_pgn)
    monkeypatch.setattr(service, "_transaction", track_online)
    pgn_job = asyncio.create_task(
        asyncio.to_thread(importer.confirm, preview.token, confirm_game(entry, "white"))
    )
    checkpoint = None
    try:
        await asyncio.wait_for(pgn_writing.wait(), 2)
        await service.start()
        await asyncio.wait_for(online_writing.wait(), 2)
        assert service.task is not None
        checkpoint = asyncio.create_task(asyncio.to_thread(sessions.checkpoint))
        done, _ = await asyncio.wait({service.task, checkpoint}, timeout=0.1)
        assert not done
        assert (await service.status()).account is not None
    finally:
        release.set()
        await asyncio.wait_for(pgn_job, 2)
        if checkpoint is not None:
            await asyncio.wait_for(checkpoint, 2)

    await asyncio.wait_for(service.task, 2)
    account = (await service.status()).account
    assert account is not None and account.state.progress.imported == 1
    assert store.get(entry.entry_id) is not None and saved(service, gid(1)) is not None


@pytest.mark.anyio
async def test_cancelling_a_database_batch_keeps_the_restore_gate_reserved(
    setup: tuple[Lichess, APIStub, Path],
) -> None:
    service, _, _ = setup
    loop = asyncio.get_running_loop()
    entered, restore_entered = asyncio.Event(), asyncio.Event()
    release = Event()

    def batch(_connection: Connection) -> None:
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(5)

    async def restore() -> None:
        async with service.gate.enter(exclusive=True) as granted:
            assert granted
            restore_entered.set()

    job = asyncio.create_task(service.db(batch, write=True))
    await asyncio.wait_for(entered.wait(), 2)
    job.cancel()
    restore_job = asyncio.create_task(restore())
    try:
        await asyncio.sleep(0)
        assert service.gate.restoring and not restore_entered.is_set()
    finally:
        release.set()
        await asyncio.wait_for(restore_job, 2)
    with pytest.raises(asyncio.CancelledError):
        await job
    assert restore_entered.is_set()
