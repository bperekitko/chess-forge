"""Measure the three import paths with local fixtures and a disposable SQLite database.

Run one corpus per process for independent peak RSS measurements:
PYTHONPATH=. .venv/bin/python tests/benchmark_game_import.py 5000
"""

import argparse
import asyncio
import base64
import json
import resource
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any
from unittest.mock import patch
from uuid import UUID

import chess
from httpx import ASGITransport, AsyncClient
from test_chess_com import PubAPI, record
from test_configuration import HEADERS, ORIGIN
from test_lichess import APIStub, game
from test_planner import DAY, SETUP, mission, plan

from backend.app import create_app
from backend.modules.session.service import TrainingSessions

NOW = datetime(2025, 3, 20, 12, tzinfo=UTC)
PROVIDERS = ("chess-com", "lichess")
PGN = "/api/games/imports/pgn"
SETTINGS = ("/api/games/summary", *(f"/api/game-sources/{name}" for name in PROVIDERS))
TRAINING = "/api/planner/calendar/dashboard"


def main_line(seed: int) -> tuple[tuple[str, ...], chess.Board]:
    rng = Random(seed)
    while True:
        board = chess.Board()
        moves = []
        for _ in range(24):
            if board.is_game_over():
                break
            move = rng.choice(sorted(board.legal_moves, key=chess.Move.uci))
            moves.append(board.san(move))
            board.push(move)
        if len(moves) == 24 and not board.is_game_over():
            return tuple(moves), board


def fixtures(size: int) -> tuple[PubAPI, APIStub, list[str]]:
    pubapi, lichess = PubAPI(), APIStub()
    months = defaultdict(list)
    local = []
    for index in range(size):
        day = NOW - timedelta(days=1 + (index // 2) // 10)
        san, board = main_line(index)
        match index % 5:
            case 0 | 1:
                raw = record(
                    index + 1,
                    day.date().isoformat(),
                    minute=index % 600,
                    moves=san,
                    clock="900+5",
                    opponent=f"ChessCom-{index}",
                )
                months[day.strftime("%Y/%m")].append(raw)
            case 2 | 3:
                raw = game(index + 1, int(day.timestamp() * 1000) + index, color="black")
                raw["pgn"] = raw["pgn"].split("\n\n")[0] + "\n\n1. " + " ".join(san) + " 1-0\n"
                raw.update(moves=" ".join(san), lastFen=board.fen(), lastMove=board.peek().uci())
                lichess.records["alice"].append(raw)
            case _:
                local.append(
                    f'[White "Alice"]\n[Black "Club-{index}"]\n[Result "1-0"]\n\n'
                    f"1. {' '.join(san)} 1-0\n"
                )
    pubapi.months["alice"] = dict(months)
    return pubapi, lichess, local


async def sync(client: AsyncClient, app: Any) -> None:
    for name in PROVIDERS:
        (await client.post(f"/api/game-sources/{name}/sync")).raise_for_status()
    await asyncio.gather(app.state.chess_com.task, app.state.lichess.task)


async def measure(
    client: AsyncClient,
    stop: asyncio.Event,
    samples: dict[str, list[float]],
    sessions: TrainingSessions,
    session_id: UUID,
) -> None:
    next_heartbeat = 0.0
    while not stop.is_set():
        if perf_counter() >= next_heartbeat:
            start = perf_counter()
            await asyncio.to_thread(sessions.keep_alive, session_id)
            samples["timer_write"].append((perf_counter() - start) * 1000)
            next_heartbeat = perf_counter() + 1
        for label, paths in (("settings", SETTINGS), ("training", (TRAINING,))):
            start = perf_counter()
            results = await asyncio.gather(*(client.get(path) for path in paths))
            for result in results:
                result.raise_for_status()
            samples[label].append((perf_counter() - start) * 1000)
        await asyncio.sleep(0.05)


def summarize(samples: dict[str, list[float]]) -> dict[str, Any]:
    summary = {}
    for label, values in samples.items():
        ordered = sorted(values)
        summary[label] = {
            "n": len(values),
            "median_ms": round(median(values), 2),
            "p95_ms": round(ordered[(95 * len(values) - 1) // 100], 2),
            "max_ms": round(ordered[-1], 2),
        }
    return summary


async def run(size: int, database: Path) -> dict[str, Any]:
    pubapi, lichess, local = fixtures(size)
    with (
        patch("backend.app.ChessComClient", pubapi.client),
        patch("backend.app.LichessClient", lichess.client),
        patch(
            "backend.modules.games.lichess.service.time_ns",
            return_value=int(NOW.timestamp()) * 10**9,
        ),
    ):
        app = create_app(database)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS
            ) as client,
        ):
            (await client.post("/api/configuration", json=SETUP)).raise_for_status()
            sessions = app.state.training_sessions
            sessions.planner.calendar_today = sessions.today = lambda: datetime.fromisoformat(
                DAY
            ).date()
            saved = (await client.post("/api/planner/plans", json=plan())).raise_for_status().json()
            active = (
                (
                    await client.post(
                        "/api/planner/sessions",
                        json={"mission_id": mission(saved)["id"], "day": DAY},
                    )
                )
                .raise_for_status()
                .json()
            )
            assert active["running"]
            session_id = UUID(active["id"])
            for name in PROVIDERS:
                (
                    await client.put(
                        f"/api/game-sources/{name}/account",
                        json={
                            "username": "alice",
                            "confirmed": True,
                            "filters": {"count": size, "startup": False},
                        },
                    )
                ).raise_for_status()

            idle_stop = asyncio.Event()
            idle: dict[str, list[float]] = defaultdict(list)
            idle_probe = asyncio.create_task(measure(client, idle_stop, idle, sessions, session_id))
            await asyncio.sleep(0.6)
            idle_stop.set()
            await idle_probe
            busy_stop = asyncio.Event()
            busy: dict[str, list[float]] = defaultdict(list)
            probe = asyncio.create_task(measure(client, busy_stop, busy, sessions, session_id))
            started = perf_counter()
            online = asyncio.create_task(sync(client, app))
            try:
                # 100 records per request keeps even the longest corpus below PGN limits.
                for lower in range(0, len(local), 100):
                    data = "\n".join(local[lower : lower + 100]).encode()
                    preview = (
                        (
                            await client.post(
                                f"{PGN}/preview",
                                json={
                                    "files": [
                                        {
                                            "name": f"club-{lower}.pgn",
                                            "content_base64": base64.b64encode(data).decode(),
                                        }
                                    ]
                                },
                            )
                        )
                        .raise_for_status()
                        .json()
                    )
                    decisions = {
                        entry["entry_id"]: {"action": "create", "color": "white"}
                        for entry in preview["files"][0]["games"]
                    }
                    receipt = (
                        (
                            await client.post(
                                f"{PGN}/{preview['token']}/confirm",
                                json={"decisions": decisions},
                            )
                        )
                        .raise_for_status()
                        .json()
                    )
                    assert receipt["counts"].get("created") == len(decisions), receipt["counts"]
                local_seconds = perf_counter() - started
                await online
                initial_seconds = perf_counter() - started
            finally:
                busy_stop.set()
                await probe
            summary = (await client.get(SETTINGS[0])).raise_for_status().json()
            active = (
                (await client.get("/api/planner/sessions", params={"day": DAY}))
                .raise_for_status()
                .json()
            )
            assert active["running"] and active["active_ms"] > 0
            assert summary["total"] == size, summary
            assert summary["providers"] == {
                "pgn": size // 5,
                "chess_com": size * 2 // 5,
                "lichess": size * 2 // 5,
            }

            # Add one recent game per provider without changing the configured selection.
            latest = NOW - timedelta(minutes=5)
            raw = record(size + 1, latest.date().isoformat(), opponent="ChessCom-New")
            pubapi.months["alice"][latest.strftime("%Y/%m")].append(raw)
            lichess.records["alice"].append(game(size + 2, int(latest.timestamp() * 1000)))
            requests_before = len(pubapi.requests), len(lichess.streams())
            started = perf_counter()
            await sync(client, app)
            incremental_seconds = perf_counter() - started
            cc = (await app.state.chess_com.status()).account.state.progress
            li = (await app.state.lichess.status()).account.state.progress
            assert cc.imported == li.imported == 1
            assert (await client.get(SETTINGS[0])).raise_for_status().json()["total"] == size + 2

        with closing(sqlite3.connect(database)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
            assert conn.execute("SELECT COUNT(*) FROM game_move").fetchone()[0] == 24 * size + 4
        return {
            "games": size,
            "initial_s": round(initial_seconds, 3),
            "pgn_done_s": round(local_seconds, 3),
            "incremental_s": round(incremental_seconds, 3),
            "incremental_chess_com_archives": cc.archives_checked,
            "incremental_chess_com_requests": len(pubapi.requests) - requests_before[0],
            "incremental_lichess_streams": len(lichess.streams()) - requests_before[1],
            "incremental_lichess_records": li.scanned,
            "sqlite_mib": round(database.stat().st_size / 1024**2, 2),
            "peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
            "idle": summarize(idle),
            "during_import": summarize(busy),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("games", type=int, choices=(100, 1000, 5000))
    with TemporaryDirectory(prefix="chessforge-benchmark-") as folder:
        result = asyncio.run(run(parser.parse_args().games, Path(folder) / "benchmark.sqlite3"))
    print(json.dumps(result, indent=2))
