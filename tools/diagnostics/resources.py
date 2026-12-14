"""Linux-only, disposable full-game Stockfish resource trials."""

import argparse
import asyncio
import json
import os
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any, TypedDict
from uuid import UUID, uuid4

import chess.pgn
import httpx
from fastapi import FastAPI
from sqlalchemy import text

from backend.api.health import health_router
from backend.app import initialize
from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine, write_transaction
from backend.database.migration import migrate_database
from backend.modules.analysis.critical import CriticalExecutor
from backend.modules.analysis.queue import Queue, Work
from backend.modules.analysis.standard import prepare_request
from backend.modules.analysis.store import AnalysisStore
from backend.modules.analysis.worker import Worker
from backend.modules.engines.binary import fingerprint, validate_uci
from backend.modules.engines.hardware import detect_hardware, thermal_channels
from backend.modules.engines.releases import EngineError, Releases
from backend.modules.engines.resources import Settings
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore, Installation
from backend.modules.engines.thermal import ThermalMonitor, ThermalStatus
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import GameStore

CORPUS = Path(__file__).parent / "evidence/rated-corpus.json"
PILOT = ("kx4qqGRA",)
SUSTAINED = ("f6onZXFC", "0t47yGWi", "Izd5yBQC")
HASH_MIB = 128
START_MAX_C = 70
NEAR_STOP_C = 2
NEAR_STOP_LIMIT = 10
THROTTLE = Path("/sys/devices/system/cpu")
RAPL_PACKAGE = Path("/sys/class/powercap/intel-rapl:0")


class PackageEnergy:
    def __init__(self, fd: int | None = None) -> None:
        self.fd = fd
        self.previous: int | None = None
        self.total_uj = 0
        self.maximum_uj: int | None = None
        try:
            if (RAPL_PACKAGE / "name").read_text().strip() == "package-0":
                maximum = int((RAPL_PACKAGE / "max_energy_range_uj").read_text())
                if maximum > 0:
                    self.maximum_uj = maximum
        except (OSError, ValueError):
            pass

    def sample(self) -> None:
        if self.maximum_uj is None:
            return
        try:
            current = int(
                (RAPL_PACKAGE / "energy_uj").read_text()
                if self.fd is None
                else os.pread(self.fd, 32, 0)
            )
        except (OSError, ValueError):
            self.maximum_uj = None
            return
        if not 0 <= current < self.maximum_uj:
            self.maximum_uj = None
            return
        if self.previous is not None:
            self.total_uj += (current - self.previous) % self.maximum_uj
        self.previous = current


def throttle_counts() -> dict[Path, int]:
    # Package counts are mirrored across logical CPUs. Report the maximum delta
    # per counter type, which also avoids summing duplicate core counters.
    counts = {}
    for path in THROTTLE.glob("cpu[0-9]*/thermal_throttle/*_throttle_count"):
        try:
            counts[path] = int(path.read_text())
        except (OSError, ValueError):
            continue
    return counts


def throttle_delta(before: dict[Path, int], after: dict[Path, int], name: str) -> int | None:
    return max(
        (after[p] - value for p, value in before.items() if p in after and p.name == name),
        default=None,
    )


def linux_usage(pid: int) -> tuple[float, float] | None:
    try:
        # Everything after the last ')' starts at proc stat field 3.
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        cpu_s = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        rss_mib = int(fields[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20
        return cpu_s, rss_mib
    except (OSError, ValueError, IndexError):
        return None


class TrialThermal(ThermalMonitor):
    def __init__(self) -> None:
        super().__init__(thermal_channels(), self.observe)
        self.samples: Counter[str] = Counter()
        self.near_stop = 0
        self.minimum_margin: float | None = None
        self.last: ThermalStatus | None = None

    def observe(self, status: ThermalStatus) -> None:
        self.last = status
        self.samples[status.level] += 1
        if status.temperature_c is not None and status.stop_c is not None:
            margin = status.stop_c - status.temperature_c
            self.minimum_margin = (
                margin if self.minimum_margin is None else min(margin, self.minimum_margin)
            )
            self.near_stop += 0 < margin <= NEAR_STOP_C

    async def sample(self) -> ThermalStatus:
        status = await super().sample()
        if status.level == "unavailable":
            raise EngineError("diagnostic_sensor_unavailable", "CPU sensor unavailable.")
        if self.near_stop >= NEAR_STOP_LIMIT:
            raise EngineError("diagnostic_thermal_margin", "Repeated samples near thermal stop.")
        return status


class TrialWorker(Worker):
    def __init__(
        self,
        queue: Queue,
        engines: Engines,
        monitor: TrialThermal,
        cooling: bool,
    ) -> None:
        super().__init__(queue, engines, CriticalExecutor(queue.store))
        self.monitor = monitor
        self.cooling = cooling
        self.cooling_intervals: list[dict[str, float | None]] = []

    async def _thermal(self) -> ThermalMonitor:
        return self.monitor

    async def _cool(self, monitor: ThermalMonitor, job: Work) -> None:
        # Resource trials select their cooling mode in tick().
        return

    async def tick(self) -> None:
        status = self.monitor.last
        if self.cooling and status is not None and status.level == "warning":
            start = monotonic()
            await self.monitor.cooldown()
            after = self.monitor.last
            self.cooling_intervals.append(
                dict(
                    elapsed_s=monotonic() - start,
                    before_c=status.temperature_c,
                    after_c=after.temperature_c if after else None,
                )
            )
        await super().tick()


async def baseline(monitor: TrialThermal) -> list[float]:
    stable = []
    deadline = monotonic() + 180
    while monotonic() < deadline:
        status = await monitor.sample()
        peak = monitor.peak_c
        if status.level == "normal" and peak is not None and peak <= START_MAX_C:
            stable.append(peak)
            if len(stable) == 5:
                return stable
        else:
            stable.clear()
        monitor.peak_c = None
        await asyncio.sleep(1)
    raise EngineError("diagnostic_baseline", "CPU did not reach the initial temperature range.")


def boards_for(game: dict[str, Any]) -> Iterator[chess.Board]:
    board = chess.Board(game["headers"].get("FEN", chess.STARTING_FEN))
    yield board.copy()
    for move in game["moves"]:
        board.push_uci(move)
        yield board.copy()


def add_games(store: AnalysisStore, ids: tuple[str, ...], profile: UUID) -> list[Game]:
    corpus = json.loads(CORPUS.read_text())["games"]
    rows = {row["headers"]["Site"].rsplit("/", 1)[-1]: row for row in corpus}
    games = []
    for game_id in ids:
        row = rows[game_id]
        board = chess.Board()
        pgn = chess.pgn.Game(headers=row["headers"])
        node: chess.pgn.GameNode = pgn
        moves = []
        for ply, uci in enumerate(row["moves"], 1):
            move = board.parse_uci(uci)
            node = node.add_variation(move)
            moves.append(Move(ply=ply, uci=uci, san=board.san(move)))
            board.push(move)
        game = Game(
            profile_id=profile,
            user_color="black" if game_id in {"kx4qqGRA", "Izd5yBQC"} else "white",
            initial_fen=chess.STARTING_FEN,
            result=row["headers"]["Result"],
            primary_source=GameSource(provider="pgn", original_pgn=str(pgn)),
            moves=tuple(moves),
        )
        store.games.create(game)
        games.append(game)
    return games


async def probe(
    client: httpx.AsyncClient,
    engines: Engines,
    latency: list[float],
    usage: list[tuple[int, float, float]],
    energy: PackageEnergy,
) -> None:
    while True:
        energy.sample()
        start = monotonic()
        response = await client.get("/api/health")
        response.raise_for_status()
        latency.append((monotonic() - start) * 1000)
        transport = engines.analysis.transport
        if transport is not None:
            measurement = linux_usage(transport.get_pid())
            if measurement is not None:
                usage.append((transport.get_pid(), *measurement))
        await asyncio.sleep(0.25)


class GameMeasurement(TypedDict):
    game: str
    plies: int
    elapsed_s: float
    status: str
    reason: str | None
    standard_expected: int
    standard_eligible: int
    critical_recorded: int
    critical_eligible: int
    critical_active_ms: int


async def run_game(worker: TrialWorker, game: Game, game_id: str, threads: int) -> GameMeasurement:
    with worker.engines.reserve_analysis() as owner:
        spec = await prepare_request(game.id, 0, worker.engines, owner)
    if (spec.configuration.threads, spec.configuration.hash_mib) != (threads, HASH_MIB):
        raise RuntimeError("Effective resources differ from the requested configuration.")
    start = monotonic()
    job = worker.queue.enqueue([spec])[0]
    async with asyncio.timeout(900):
        while job.status in {"queued", "running"}:
            await worker.tick()
            job = worker.queue.get(job.run.id)
    elapsed = monotonic() - start
    worker.queue.validate_snapshot()
    evidence = worker.queue.store.read(job.run.id)
    assert evidence is not None
    coverage = evidence.run.coverage
    if job.status == "completed" and (
        coverage.positions_recorded != len(game.moves) + 1
        or coverage.moves_recorded != len(game.moves)
    ):
        raise RuntimeError("Completed game has incomplete coverage.")
    critical = [p for p in evidence.positions if p.purpose.startswith("critical_")]
    consumed = job.checkpoint.get("consumed_ms", 0) if isinstance(job.checkpoint, dict) else 0
    assert isinstance(consumed, int)
    return GameMeasurement(
        game=game_id,
        plies=len(game.moves),
        elapsed_s=elapsed,
        status=job.status,
        reason=job.reason,
        standard_expected=len(game.moves) + 1,
        standard_eligible=coverage.positions_eligible,
        critical_recorded=len(critical),
        critical_eligible=sum(p.eligibility == "eligible" for p in critical),
        critical_active_ms=consumed,
    )


async def trial(
    work: Path,
    installation: Installation,
    ids: tuple[str, ...],
    threads: int,
    cooling: bool,
    minimum_seconds: int = 0,
    package_energy_fd: int | None = None,
) -> dict[str, object]:
    path = work / "trial.sqlite3"
    db = create_database_engine(path)
    migrate_database(db, path)
    initialize(db)
    gate = RestoreGate()
    engines = Engines(EngineStore(db), work, gate, Releases())
    store = AnalysisStore(GameStore(db), gate)
    monitor = TrialThermal()
    energy = PackageEnergy(package_energy_fd)
    worker = TrialWorker(Queue(store), engines, monitor, cooling)
    latency: list[float] = []
    idle_latency: list[float] = []
    usage: list[tuple[int, float, float]] = []
    rows: list[GameMeasurement] = []
    app = FastAPI()
    app.include_router(health_router(db))
    result: dict[str, object] = {}
    start: float | None = None
    before = {}
    stopped: str | None = None
    try:
        profile = uuid4()
        with write_transaction(db) as connection:
            connection.execute(
                text("INSERT INTO user_profile (id, slot, display_name) VALUES (:id, 1, 'Player')"),
                {"id": profile.hex},
            )
            engines.store.activate(connection, installation)
        engines.resource_store.save_settings(
            Settings(profile="custom", threads=threads, hash_mib=HASH_MIB)
        )
        games = add_games(store, ids, profile)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://diagnostic"
        ) as client:
            for _ in range(10):
                sent = monotonic()
                response = await client.get("/api/health")
                response.raise_for_status()
                idle_latency.append((monotonic() - sent) * 1000)
                await asyncio.sleep(0.1)
            result["baseline_c"] = await baseline(TrialThermal())
            before = throttle_counts()
            start = monotonic()
            energy.sample()
            sampler = asyncio.create_task(probe(client, engines, latency, usage, energy))
            try:
                while True:
                    for game_id, game in zip(ids, games, strict=True):
                        row = await run_game(worker, game, game_id, threads)
                        rows.append(row)
                        if row["status"] != "completed":
                            stopped = row["reason"] or row["status"]
                            break
                    if stopped is not None or monotonic() - start >= minimum_seconds:
                        break
                    games = add_games(store, ids, profile)
            finally:
                sampler.cancel()
                await asyncio.gather(sampler, return_exceptions=True)
                if not sampler.cancelled():
                    sampler.result()
    except (EngineError, TimeoutError) as error:
        stopped = error.code if isinstance(error, EngineError) else "diagnostic_timeout"
    finally:
        elapsed = monotonic() - start if start is not None else None
        if elapsed is not None:
            energy.sample()
        after = throttle_counts() if start is not None else {}
        await engines.close()
        db.dispose()
    cpu_s_by_pid = {}
    for pid, cpu_s, _ in usage:
        cpu_s_by_pid[pid] = cpu_s
    eligible = sum(row["standard_eligible"] + row["critical_eligible"] for row in rows)
    if monitor.samples["unavailable"]:
        stopped = "diagnostic_sensor_unavailable"
    return dict(
        **result,
        threads=threads,
        hash_mib=HASH_MIB,
        bounded_cooling=cooling,
        elapsed_s=elapsed,
        games=rows,
        cooling_intervals=worker.cooling_intervals,
        stopped=stopped,
        eligible_per_s=eligible / elapsed if elapsed else None,
        mean_package_power_w=energy.total_uj / 1_000_000 / elapsed
        if elapsed and energy.maximum_uj is not None
        else None,
        engine_cpu_percent_one_core=100 * sum(cpu_s_by_pid.values()) / elapsed
        if elapsed and usage
        else None,
        engine_sampled_peak_rss_mib=max((rss for _, _, rss in usage), default=None),
        peak_c=monitor.peak_c,
        thermal_samples=dict(monitor.samples),
        near_stop=monitor.near_stop,
        minimum_margin_c=monitor.minimum_margin,
        core_throttle_delta=throttle_delta(before, after, "core_throttle_count"),
        package_throttle_delta=throttle_delta(before, after, "package_throttle_count"),
        idle_health_median_ms=median(idle_latency) if idle_latency else None,
        health_samples=len(latency),
        health_p95_ms=quantiles(latency, n=20, method="inclusive")[18]
        if len(latency) > 1
        else None,
        health_max_ms=max(latency, default=None),
    )


async def main(args: argparse.Namespace) -> None:
    binary = args.binary.resolve(strict=True)
    identity = await validate_uci(binary)
    installation = Installation(
        id=uuid4(),
        origin="external",
        path=str(binary),
        name=identity["name"],
        reported_version=identity["name"].split()[1],
        sha256=fingerprint(binary),
        validated_at=1,
    )
    ids = PILOT if args.phase == "pilot" else SUSTAINED
    with args.output.open("x") as output:
        metadata = dict(
            phase=args.phase,
            order=args.threads,
            games=ids,
            bounded_cooling=args.cooling,
            minimum_seconds=args.minimum_seconds,
            started=datetime.now(UTC).isoformat(),
            engine=identity,
            sha256=installation.sha256,
            corpus_sha256=sha256(CORPUS.read_bytes()).hexdigest(),
            hardware=detect_hardware().model_dump(exclude={"fingerprint"}),
        )
        print(json.dumps(metadata), file=output, flush=True)
        for threads in args.threads:
            with TemporaryDirectory(prefix="chess-forge-resource-") as work:
                row = await trial(
                    Path(work),
                    installation,
                    ids,
                    threads,
                    args.cooling,
                    args.minimum_seconds,
                    args.package_energy_fd,
                )
            print(json.dumps(row), file=output, flush=True)
            print(json.dumps(row), flush=True)
            if row["stopped"] in {"thermal_critical", "diagnostic_sensor_unavailable"}:
                raise SystemExit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("phase", choices=("pilot", "sustained"))
    parser.add_argument("threads", nargs="+", type=int, choices=(1, 2, 3, 5, 10))
    parser.add_argument("--cooling", action="store_true")
    parser.add_argument("--minimum-seconds", type=int, default=0)
    parser.add_argument("--package-energy-fd", type=int)
    asyncio.run(main(parser.parse_args()))
