"""Run the isolated Stage 09.3.1 experiment against a saved Chess.com archive."""

import argparse
import asyncio
import hashlib
import io
import json
import random
from pathlib import Path
from time import monotonic

import chess.engine
import chess.pgn

from backend.modules.engines.hardware import (
    cpu_counters,
    cpu_percent,
    detect_hardware,
    sample_process,
    thermal_channels,
)
from backend.modules.engines.resources import Settings, resolve_resources
from backend.modules.engines.thermal import ThermalMonitor
from tools.diagnostics.analysis import evaluation

GAME_IDS = ("5246840499", "5343626617", "5343444371", "5343780083")
DEPTHS = (14, 16, 18, 20, 22, 24)
VERSION = "calibration-v1"


async def run(args):
    archive = json.loads(args.archive.read_text())
    games = {entry["url"].rsplit("/", 1)[-1]: entry for entry in archive["games"]}
    transport, engine = await chess.engine.popen_uci(str(args.engine.resolve()))
    try:
        hardware = detect_hardware()
        values = resolve_resources(Settings(), hardware, engine.options).effective
        options = {"Threads": values.threads, "Hash": values.hash_mib, "UCI_ShowWDL": True}
        await engine.configure(options)
        thermal = ThermalMonitor(thermal_channels(), lambda _: None)
        with args.output.open("x", encoding="utf-8") as output:

            def emit(row):
                output.write(json.dumps(row, separators=(",", ":")) + "\n")
                output.flush()

            emit(
                dict(
                    methodology=VERSION,
                    engine=engine.id,
                    executable_sha256=hashlib.file_digest(
                        io.BytesIO(args.engine.read_bytes()), "sha256"
                    ).hexdigest(),
                    archive_sha256=hashlib.sha256(args.archive.read_bytes()).hexdigest(),
                    options=options,
                    hardware=hardware.model_dump(mode="json"),
                )
            )

            async def search(board, game_id, ply, depth, multipv=1, played=None, repeat=False):
                await thermal.sample()
                start, cpu = monotonic(), cpu_counters()

                async def analyse():
                    return await engine.analyse(
                        board,
                        chess.engine.Limit(depth=depth, time=5 if depth <= 24 else 10),
                        multipv=multipv,
                        root_moves=[played] if played else None,
                        game=object(),
                    )

                infos = await asyncio.wait_for(thermal.guard(analyse), 15)
                elapsed = monotonic() - start
                process = sample_process(transport.get_pid())
                emit(
                    dict(
                        game=game_id,
                        ply=ply,
                        fen=board.fen(),
                        depth=depth,
                        multipv=multipv,
                        forced=played.uci() if played else None,
                        repeat=repeat,
                        seconds=round(elapsed, 6),
                        cpu=cpu_percent(cpu, cpu_counters()),
                        peak_rss=process.peak_memory_bytes,
                        peak_c=thermal.peak_c,
                        lines=[
                            evaluation(info, chess.WHITE)
                            | {key: info.get(key) for key in ("depth", "nodes", "nps")}
                            | {
                                "bound": info.get("upperbound", False)
                                or info.get("lowerbound", False)
                            }
                            for info in infos
                        ],
                    )
                )

            tasks = []
            extras = []
            for game_id in GAME_IDS:
                game = chess.pgn.read_game(io.StringIO(games[game_id]["pgn"]))
                assert game is not None and not game.errors
                nodes = [game, *game.mainline()]
                last = len(nodes) - 1
                plies = sorted({6, last // 3, last // 2, 2 * last // 3, last - 4, last - 2})
                emit(dict(game=game_id, headers=dict(game.headers), moves=last, sample=plies))
                for ply in sorted(set(plies) | {p + 1 for p in plies}):
                    board = nodes[ply].board()
                    tasks.extend((board, game_id, ply, depth) for depth in DEPTHS)
                for ply in (plies[2], plies[-1]):
                    board = nodes[ply].board()
                    extras.append((board, game_id, ply, 18, 1, None, True))
                    extras.extend((board, game_id, ply, 18, pv) for pv in (3, 5))
                    extras.append((board, game_id, ply, 18, 1, nodes[ply + 1].move))
                    extras.extend((nodes[p].board(), game_id, p, 26) for p in (ply, ply + 1))
            random.Random(931).shuffle(tasks)
            # Shuffle depth order within each board.
            tasks.sort(key=lambda task: (GAME_IDS.index(task[1]), task[2]))
            try:
                async with asyncio.timeout(args.seconds):
                    for task in extras + tasks:
                        await search(*task)
            except Exception as error:
                emit(dict(stopped=type(error).__name__, detail=str(error)))
                raise
            emit(dict(completed=True, peak_c=thermal.peak_c))
    finally:
        transport.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=540)
    asyncio.run(run(parser.parse_args()))
