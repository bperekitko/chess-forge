import asyncio
import hashlib
import os
import sys
from math import ceil
from pathlib import Path
from uuid import UUID, uuid4

import chess
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError
from test_engines import GitHub
from test_engines import app_client as shared_app_client

from backend.modules.engines import analysis
from backend.modules.engines.analysis import Position
from backend.modules.engines.hardware import MIB, Hardware
from backend.modules.engines.releases import EngineError
from backend.modules.engines.store import Installation

app_client = shared_app_client

ROOT = "/api/engines/analysis"
BLACK = chess.Board()
BLACK.push_uci("e2e4")
REQUEST = {
    "fen": BLACK.fen(en_passant="fen"),
    "root_fen": chess.STARTING_FEN,
    "moves": ["e2e4"],
    "limits": {"depth": 3, "nodes": 500, "time_ms": 200},
    "multipv": 2,
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def hardware() -> Hardware:
    return Hardware(
        cpu_model="Fixture CPU",
        architecture="x86_64",
        physical_cores=4,
        logical_threads=8,
        affinity_threads=8,
        effective_threads=8,
        cpu_capacity=8,
        ram_total_bytes=8192 * MIB,
        ram_available_bytes=6144 * MIB,
        effective_ram_total_bytes=8192 * MIB,
        effective_ram_available_bytes=6144 * MIB,
        ram_utilization_percent=25,
        cpu_temperature_c=None,
        fingerprint="fixture",
    )


@pytest.fixture
def peer(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    hardware: Hardware,
) -> tuple[Path, Path, Path]:
    app, _, _ = app_client
    monkeypatch.setattr("backend.modules.engines.service.detect_hardware", lambda: hardware)
    monkeypatch.setattr("backend.modules.engines.benchmark.detect_hardware", lambda: hardware)
    return make_peer(app, tmp_path, monkeypatch)


def make_peer(
    app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    executable, trace, mode = (tmp_path / name for name in ("engine", "trace", "mode"))
    mode.write_text("normal")
    executable.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        "from pathlib import Path\n"
        f"mode = Path({str(mode)!r})\n"
        f"trace = open({str(trace)!r}, 'a', buffering=1)\n"
        "print('pid', os.getpid(), file=trace)\n"
        "for command in sys.stdin:\n"
        "    command = command.strip()\n"
        "    print(command, file=trace)\n"
        "    if command == 'uci':\n"
        "        print('id name Stockfish 19')\n"
        "        print('option name MultiPV type spin default 1 min 1 max 8')\n"
        "        print('option name Threads type spin default 1 min 1 max 16')\n"
        "        print('option name Hash type spin default 16 min 1 max 1024')\n"
        "        print('uciok', flush=True)\n"
        "    elif command == 'isready': print('readyok', flush=True)\n"
        "    elif command.startswith('go'):\n"
        "        while mode.read_text() == 'stall':\n"
        "            import time; time.sleep(0.01)\n"
        "        if mode.read_text() == 'crash': sys.exit(7)\n"
        "        if mode.read_text() == 'benchmark':\n"
        "            depth = command.split()[2]\n"
        "            print(f'info depth {depth} score cp 35 nodes 42 nps 84 time 500')\n"
        "            print('bestmove (none)', flush=True)\n"
        "            continue\n"
        "        if mode.read_text() in ('empty', 'unscored', 'partial', 'terminal'):\n"
        "            if mode.read_text() in ('unscored', 'partial'):\n"
        "                print('info depth 3 multipv 1 nodes 42 pv e7e5')\n"
        "            if mode.read_text() == 'partial':\n"
        "                print('info multipv 2 score cp 0')\n"
        "            if mode.read_text() == 'terminal':\n"
        "                print('info score mate 0')\n"
        "            print('bestmove e7e5' if mode.read_text() != 'terminal' "
        "else 'bestmove (none)', flush=True)\n"
        "            continue\n"
        "        print('info depth 3 seldepth 4 multipv 1 score cp 35 lowerbound nodes 42 "
        "nps 84 time 500 pv e7e5')\n"
        "        print('info depth 3 multipv 2 score mate -2 pv c7c5')\n"
        "        print('bestmove e7e5', flush=True)\n"
        "    elif command == 'quit': break\n"
    )
    executable.chmod(0o700)

    def test_hash(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    monkeypatch.setattr("backend.modules.engines.service.fingerprint", test_hash)
    store = app.state.engines.store
    with store.engine.begin() as connection:
        store.activate(
            connection,
            Installation(
                id=uuid4(),
                origin="external",
                name="Stockfish 19",
                path=str(executable),
                sha256=test_hash(executable),
                validated_at=1,
            ),
        )
    return executable, trace, mode


@pytest.mark.parametrize(
    "change",
    [
        {"fen": "8/8/8/8/8/8/8/8 w - - 0 1"},
        {"fen": chess.STARTING_FEN},
        {"root_fen": None},
        {"moves": ["e2e5"]},
        {"moves": ["0000"]},
        {"limits": {}},
        {"limits": {"depth": 41}},
        {"limits": {"time_ms": True}},
        {"multipv": 9},
        {"options": {"Threads": 8}},
    ],
)
def test_invalid_position_or_limits(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Position.model_validate(REQUEST | change)


async def wait_for_go(trace: Path, count: int) -> None:
    async with asyncio.timeout(5):
        while not trace.exists() or trace.read_text().count("\ngo ") < count:
            await asyncio.sleep(0.01)


def check_dead(pid: int) -> None:
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.anyio
async def test_reuse_scores_limits_and_fingerprint(
    app_client: tuple[FastAPI, AsyncClient, GitHub], peer: tuple[Path, Path, Path]
) -> None:
    app, client, _ = app_client
    executable, trace, _ = peer
    assert (await client.get(ROOT)).json()["state"] == "idle"
    for _ in range(2):
        result = (await client.post(ROOT, json=REQUEST)).raise_for_status().json()
        first, second = result["lines"]
        assert first == {
            "multipv": 1,
            "centipawns": -35,
            "mate": None,
            "mate_winner": None,
            "score_bound": "upper",
            "pv": ["e7e5"],
            "nodes": 42,
            "nps": 84,
            "depth": 3,
            "seldepth": 4,
            "engine_time_seconds": 0.5,
        }
        assert second["mate"] == 2 and second["centipawns"] is None
        assert second["mate_winner"] == "white"
        assert second["nodes"] is None
        assert result["limits"] == REQUEST["limits"]
        assert result["configuration"] == {"Threads": 4, "Hash": 256, "MultiPV": 2}
        assert result["engine"]["sha256"] == hashlib.sha256(executable.read_bytes()).hexdigest()
    commands = trace.read_text().splitlines()
    assert sum(line.startswith("pid ") for line in commands) == 1
    assert commands.count("ucinewgame") == 2
    assert commands.count("position startpos moves e2e4") == 2
    go = next(line for line in commands if line.startswith("go "))
    assert all(limit in go for limit in ("depth 3", "nodes 500", "movetime 200"))
    diagnostics = (await client.get(ROOT)).raise_for_status().json()
    assert diagnostics["state"] == "ready" and diagnostics["options"][0]["name"] == "MultiPV"
    pid = app.state.engines.analysis.transport.get_pid()
    executable.write_text("changed")
    failure = await client.post(ROOT, json=REQUEST)
    assert failure.status_code == 503 and failure.json()["detail"]["code"] == "changed"
    check_dead(pid)


@pytest.mark.anyio
async def test_forced_search_uses_uci_searchmoves_at_the_unrestricted_root(
    app_client: tuple[FastAPI, AsyncClient, GitHub], peer: tuple[Path, Path, Path]
) -> None:
    app, _, _ = app_client
    _, trace, mode = peer
    engines = app.state.engines
    position = Position.model_validate(REQUEST | {"multipv": 1})
    with engines.reserve_analysis() as owner:
        item, path = engines.analysis_selection()
        configuration = await engines.analysis.standard_configuration(
            item, path, engines.analysis_resources, owner=owner
        )
        for root_move in (None, "e7e5"):
            charges: list[int] = []
            result = await engines.analysis.run(
                position,
                engines.analysis_selection,
                engines.analysis_resources,
                owner=owner,
                expected=configuration,
                root_move=root_move,
                hard_deadline=True,
                record_active_ms=charges.append,
            )
            assert charges == [ceil(result.duration_seconds * 1000)]
            assert 0 < charges[0] <= 200
    commands = trace.read_text().splitlines()
    assert commands.count("position startpos moves e2e4") == 2
    assert commands.count("ucinewgame") == 2
    first, second = [command for command in commands if command.startswith("go ")]
    assert second == first + " searchmoves e7e5"
    pid = engines.analysis.transport.get_pid()
    mode.write_text("stall")
    charges = []
    with engines.reserve_analysis() as owner, pytest.raises(EngineError) as timeout:
        await engines.analysis.run(
            position,
            engines.analysis_selection,
            engines.analysis_resources,
            owner=owner,
            expected=configuration,
            hard_deadline=True,
            record_active_ms=charges.append,
        )
    assert timeout.value.code == "search_timeout"
    assert charges == [200]
    check_dead(pid)


@pytest.mark.anyio
@pytest.mark.parametrize("output", ["empty", "unscored"])
@pytest.mark.parametrize("multipv", [1, 2])
async def test_analysis_rejects_missing_evaluation(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    output: str,
    multipv: int,
) -> None:
    _, client, _ = app_client
    _, trace, mode = peer
    mode.write_text(output)
    failure = await client.post(ROOT, json=REQUEST | {"multipv": multipv})
    assert failure.status_code == 503
    error = failure.json()["detail"]
    assert error["code"] == "no_evaluation" and error["message"]
    diagnostics = (await client.get(ROOT)).raise_for_status().json()
    assert diagnostics["state"] == "failed" and diagnostics["error"] == error
    check_dead(int(trace.read_text().splitlines()[0].split()[1]))
    mode.write_text("normal")
    (await client.post(ROOT, json=REQUEST)).raise_for_status()


@pytest.mark.anyio
async def test_analysis_preserves_scored_partial_and_terminal_results(
    app_client: tuple[FastAPI, AsyncClient, GitHub], peer: tuple[Path, Path, Path]
) -> None:
    _, client, _ = app_client
    _, _, mode = peer
    mode.write_text("partial")
    result = (await client.post(ROOT, json=REQUEST)).raise_for_status().json()
    assert result["multipv"] == 2
    (line,) = result["lines"]
    assert line["multipv"] == 2 and line["centipawns"] == 0
    assert line["pv"] is None and line["depth"] is None and line["mate"] is None
    mode.write_text("terminal")
    terminal = await client.post(
        ROOT, json={"fen": "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "limits": {"depth": 3}}
    )
    (line,) = terminal.raise_for_status().json()["lines"]
    assert line["mate"] == 0 and line["mate_winner"] == "white" and line["pv"] is None


@pytest.mark.anyio
async def test_cancel_timeout_crash_restart_and_mutation(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, client, _ = app_client
    _, trace, mode = peer
    mode.write_text("stall")
    position = REQUEST | {"limits": {"depth": 3}}
    active = asyncio.create_task(client.post(ROOT, json=position))
    await wait_for_go(trace, 1)
    pid = app.state.engines.analysis.transport.get_pid()
    assert (await client.post(ROOT, json=position)).status_code == 409
    assert (
        await client.post("/api/engines/installations", json={"tag": "sf_19", "confirmed": True})
    ).status_code == 409
    assert (await client.get("/api/planner/calendar/dashboard")).is_success
    assert (await client.delete(ROOT)).status_code == 204
    assert (await active).json()["detail"]["code"] == "cancelled"
    check_dead(pid)
    with monkeypatch.context() as patch:
        patch.setattr(analysis, "SEARCH_TIMEOUT", 0.1)
        assert (await client.post(ROOT, json=position)).status_code == 504
    mode.write_text("crash")
    assert (await client.post(ROOT, json=position)).json()["detail"]["code"] == "engine_terminated"
    mode.write_text("normal")
    (await client.post(ROOT, json=position)).raise_for_status()
    pid = app.state.engines.analysis.transport.get_pid()
    response = await client.post(
        "/api/engines/installations", json={"tag": "sf_19", "confirmed": True}
    )
    assert response.status_code == 202
    await asyncio.wait_for(app.state.engines.task, 5)
    check_dead(pid)
    assert "quit" in trace.read_text().splitlines()


@pytest.mark.anyio
@pytest.mark.parametrize("cancel", [False, True])
async def test_restore_drains_search_and_requires_revalidation(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    cancel: bool,
) -> None:
    app, client, _ = app_client
    _, trace, mode = peer
    backup = (await client.post("/api/backups")).raise_for_status().json()
    preview = (await client.post(f"/api/backups/{UUID(backup['id'])}/preview")).raise_for_status()
    mode.write_text("stall")
    active = asyncio.create_task(client.post(ROOT, json=REQUEST | {"limits": {"depth": 3}}))
    await wait_for_go(trace, 1)
    engine_analysis = app.state.engines.analysis
    pid = engine_analysis.transport.get_pid()
    replacing = asyncio.Event()
    proceed = asyncio.Event()
    close = engine_analysis.close

    async def pause_before_replacement() -> None:
        await close()
        replacing.set()
        await proceed.wait()

    monkeypatch.setattr(engine_analysis, "close", pause_before_replacement)
    restore_request = {"token": preview.json()["token"]}
    restore = asyncio.create_task(client.post("/api/backups/restore", json=restore_request))
    async with asyncio.timeout(5):
        while not app.state.engines.gate.restoring:
            await asyncio.sleep(0.01)
    assert not restore.done()
    assert (await client.post(ROOT, json=REQUEST)).status_code == 503
    assert (await client.post("/api/backups/restore", json=restore_request)).status_code == 503
    try:
        if cancel:
            assert (await client.delete(ROOT)).status_code == 204
            cancelled = await asyncio.wait_for(active, 5)
            assert (
                cancelled.status_code == 409 and cancelled.json()["detail"]["code"] == "cancelled"
            )
        else:
            mode.write_text("normal")
            assert (await asyncio.wait_for(active, 5)).is_success
        await asyncio.wait_for(replacing.wait(), 5)
        check_dead(pid)
        assert (await client.delete(ROOT)).status_code == 503
        assert (await client.post("/api/backups")).status_code == 503
    finally:
        mode.write_text("normal")
        proceed.set()
        await asyncio.wait_for(restore, 5)
    assert restore.result().status_code == 204
    check_dead(pid)
    assert (await client.post(ROOT, json=REQUEST)).json()["detail"]["code"] == "unvalidated"


@pytest.mark.anyio
async def test_real_stockfish(tmp_path: Path) -> None:
    from httpx import ASGITransport
    from test_configuration import HEADERS, ORIGIN

    from backend.app import create_app

    executable = os.getenv("CHESSFORGE_TEST_STOCKFISH")
    if executable is None:
        pytest.skip("Set CHESSFORGE_TEST_STOCKFISH to a trusted native Stockfish binary.")
    app = create_app(tmp_path / "engine.sqlite3")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        response = await client.post(
            "/api/engines/selection", json={"path": executable, "confirmed": True}
        )
        assert response.status_code == 202
        await asyncio.wait_for(app.state.engines.task, 12)
        assert app.state.engines.job.status == "completed", app.state.engines.job
        first = (await client.post(ROOT, json=REQUEST)).raise_for_status().json()
        transport = app.state.engines.analysis.transport
        assert transport is not None
        pid = transport.get_pid()
        second = (
            (await client.post(ROOT, json=REQUEST | {"limits": {"nodes": 4000}, "multipv": 1}))
            .raise_for_status()
            .json()
        )
        assert app.state.engines.analysis.transport.get_pid() == pid
        assert first["engine"]["name"].startswith("Stockfish")
        assert len(first["lines"]) == 2 and len(second["lines"]) == 1
        mated = (
            (
                await client.post(
                    ROOT,
                    json={"fen": "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", "limits": {"depth": 3}},
                )
            )
            .raise_for_status()
            .json()["lines"][0]
        )
        assert mated["mate"] == 0 and mated["mate_winner"] == "white"
        for line in first["lines"] + second["lines"]:
            assert line["centipawns"] is not None and line["mate"] is None
            board = BLACK.copy()
            for move in line["pv"]:
                board.push_uci(move)
    check_dead(pid)
