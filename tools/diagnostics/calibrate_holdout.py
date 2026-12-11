"""Run isolated repeated search and complete-game calibration on the rated corpus."""

import argparse
import asyncio
import hashlib
import json
import random
from pathlib import Path
from time import monotonic

import chess.engine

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
from tools.diagnostics.calibrate import DEPTHS


def validate_line(info, board, depth, forced):
    if info is None:
        return None
    line = evaluation(info, chess.WHITE)
    bound = [name for name in ("lowerbound", "upperbound") if info.get(name)]
    if not board.turn:
        bound = [{"lowerbound": "upperbound", "upperbound": "lowerbound"}[name] for name in bound]
    pv = info.get("pv", [])
    copy = board.copy(stack=False)
    legal = bool(pv) and (forced is None or pv[0] == forced)
    for move in pv:
        if not copy.is_legal(move):
            legal = False
            break
        copy.push(move)
    wdl = line["wdl"]
    return line | dict(
        depth=info.get("depth"),
        nodes=info.get("nodes"),
        nps=info.get("nps"),
        bounds_white=bound,
        pv_legal=legal,
        eligible=bool(
            info.get("depth", 0) >= depth
            and not bound
            and legal
            and wdl is not None
            and min(wdl) >= 0
            and sum(wdl) == 1000
        ),
    )


def expectation(record, mover):
    if record.get("terminal"):
        winner = record["terminal"]["winner"]
        return 0.5 if winner is None else float(winner == mover)
    line = record["lines"][0] if record["lines"] else None
    if line and line["eligible"]:
        return line["expected"] if mover == "white" else 1 - line["expected"]
    return None


def loss(before, played):
    a, b = (expectation(row, before["turn"]) for row in (before, played))
    return max(0, a - b) if a is not None and b is not None else None


def boards_for(game):
    board = chess.Board(game["headers"].get("FEN", chess.STARTING_FEN))
    yield board.copy()
    for move in game["moves"]:
        board.push_uci(move)
        yield board.copy()


async def run(args):
    with args.engine.open("rb") as binary:
        digest = hashlib.file_digest(binary, "sha256").hexdigest()
    games = json.loads(args.corpus.read_text())["games"]
    transport, engine = await chess.engine.popen_uci(str(args.engine.resolve()))
    try:
        hardware = detect_hardware()
        values = resolve_resources(Settings(), hardware, engine.options).effective
        options = {"Threads": values.threads, "Hash": values.hash_mib, "UCI_ShowWDL": True}
        await engine.configure(options)
        thermal = ThermalMonitor(thermal_channels(), lambda _: None)
        with args.output.open("x") as output:

            def emit(row):
                output.write(json.dumps(row, separators=(",", ":")) + "\n")
                output.flush()

            initial = await thermal.sample()
            if initial.level == "unavailable":
                raise RuntimeError("Readable thermal sensors are required for calibration.")
            emit(
                dict(
                    version="rated-calibration-v2",
                    engine=engine.id,
                    executable_sha256=digest,
                    options=options,
                    hardware=hardware.model_dump(mode="json"),
                    thermal=initial.model_dump(mode="json"),
                    reference_only=args.reference_only,
                    corpus_sha256=hashlib.sha256(args.corpus.read_bytes()).hexdigest(),
                )
            )
            searches = 0

            async def search(game, board, ply, depth, mode, repeat=0, forced=None, multipv=1):
                nonlocal searches
                start = monotonic()
                cpu = cpu_counters()
                outcome = board.outcome(claim_draw=False)
                lines = []
                terminal = None
                if outcome is not None:
                    winner = outcome.winner
                    terminal = dict(
                        kind=outcome.termination.name,
                        winner=None if winner is None else ("white" if winner else "black"),
                        mate_plies=0
                        if outcome.termination == chess.Termination.CHECKMATE
                        else None,
                    )
                else:
                    if searches and searches % 20 == 0:
                        status = await thermal.sample()
                        if status.level == "warning":
                            await thermal.cooldown()

                    async def analyse():
                        latest = {}
                        time_limit = 8 if args.reference_only else (3 if depth >= 24 else 2)
                        limit = chess.engine.Limit(depth=depth, time=time_limit)
                        with await engine.analysis(
                            board,
                            limit,
                            multipv=multipv,
                            game=object(),
                            root_moves=[forced] if forced else None,
                        ) as stream:
                            async for info in stream:
                                if "score" in info:
                                    latest[info.get("multipv", 1)] = info
                        return [
                            validate_line(info, board, depth, forced)
                            for _, info in sorted(latest.items())
                        ]

                    lines = await asyncio.wait_for(
                        thermal.guard(analyse), 12 if args.reference_only else 8
                    )
                    searches += 1
                    if thermal.unavailable_observed:
                        raise RuntimeError("Thermal sensor coverage interrupted.")
                process = sample_process(transport.get_pid())
                row = dict(
                    game=game["headers"]["Site"].rsplit("/", 1)[-1],
                    turn="white" if board.turn else "black",
                    fen=board.fen(),
                    ply=ply,
                    depth=depth,
                    mode=mode,
                    repeat=repeat,
                    forced=forced.uci() if forced else None,
                    multipv=multipv,
                    terminal=terminal,
                    lines=lines,
                    seconds=round(monotonic() - start, 6),
                    peak_c=thermal.peak_c,
                    cpu=cpu_percent(cpu, cpu_counters()),
                    peak_rss=process.peak_memory_bytes,
                )
                emit(row)
                return row

            async def full(game):
                started = monotonic()
                boards = list(boards_for(game))
                standard = [
                    await search(game, board, ply, 18, "full") for ply, board in enumerate(boards)
                ]
                ranked = []
                for ply, (a, b) in enumerate(zip(standard, standard[1:], strict=False)):
                    value = loss(a, b)
                    if value is not None and value >= 0.08:
                        ranked.append((value, ply))
                standard_seconds = monotonic() - started
                verified = 0
                for _, ply in sorted(ranked, key=lambda x: (-x[0], x[1]))[:6]:
                    board = boards[ply]
                    best = await search(game, board, ply, 22, "full_verify")
                    played = await search(
                        game,
                        board,
                        ply,
                        22,
                        "full_verify",
                        forced=chess.Move.from_uci(game["moves"][ply]),
                    )
                    verified += loss(best, played) is not None
                emit(
                    dict(
                        full_game=game["headers"]["Site"],
                        plies=len(boards) - 1,
                        standard_seconds=standard_seconds,
                        total_seconds=monotonic() - started,
                        candidates=len(ranked),
                        attempted=min(len(ranked), 6),
                        verified=verified,
                    )
                )

            async def matched(game):
                ply = game["ply"]
                boards = list(boards_for(game))
                schedule = [(d, repeat) for d in DEPTHS for repeat in range(2)]
                random.Random(game["headers"]["Site"]).shuffle(schedule)
                for depth, repeat in schedule:
                    for p in (ply, ply + 1):
                        await search(game, boards[p], p, depth, "matched", repeat)
                for p in (ply, ply + 1):
                    await search(game, boards[p], p, 26, "reference")
                move = chess.Move.from_uci(game["moves"][ply])
                await search(game, boards[ply], ply, 18, "forced", forced=move)
                if game["stratum"] in {"defensive", "significant"}:
                    for count in (3, 5):
                        await search(game, boards[ply], ply, 18, "alternatives", multipv=count)

            try:
                async with asyncio.timeout(args.seconds):
                    if args.reference_only:
                        for game in games:
                            if game["cohort"] != "holdout":
                                continue
                            ply = game["ply"]
                            boards = list(boards_for(game))
                            for root in (ply, ply + 1):
                                await search(game, boards[root], root, 26, "reference_extended")
                    else:
                        # Time one complete game from each monthly source first.
                        for source in sorted({game["source"] for game in games}):
                            group = [game for game in games if game["source"] == source]
                            midpoint = sorted(group, key=lambda g: len(g["moves"]))
                            await full(midpoint[len(midpoint) // 2])
                        # Each block contains a development game and two holdout games.
                        for offset in range(12):
                            for game in (games[offset], games[offset + 12], games[offset + 24]):
                                await matched(game)
            except Exception as error:
                emit(
                    dict(
                        stopped=type(error).__name__,
                        detail=str(error),
                        searches=searches,
                        peak_c=thermal.peak_c,
                    )
                )
                raise
            emit(dict(completed=True, searches=searches, peak_c=thermal.peak_c))
    finally:
        transport.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=1500)
    parser.add_argument("--reference-only", action="store_true")
    asyncio.run(run(parser.parse_args()))
