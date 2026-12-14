"""Compare production ETA with actual wall time on matched full games."""

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any
from uuid import uuid4

from sqlalchemy import text

from backend.app import initialize
from backend.core.restore_gate import RestoreGate
from backend.database.connection import create_database_engine, write_transaction
from backend.database.migration import migrate_database
from backend.modules.analysis.critical import CriticalExecutor
from backend.modules.analysis.performance import POLL_SECONDS
from backend.modules.analysis.queue import Job, Queue
from backend.modules.analysis.standard import prepare_request
from backend.modules.analysis.store import AnalysisStore
from backend.modules.analysis.worker import Worker
from backend.modules.engines.binary import fingerprint, validate_uci
from backend.modules.engines.releases import Releases
from backend.modules.engines.resources import Settings
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore, Installation
from backend.modules.engines.thermal import ThermalMonitor
from backend.modules.games.store import GameStore
from tools.diagnostics.resources import HASH_MIB, TrialThermal, add_games


class ObservedWorker(Worker):
    async def _thermal(self) -> ThermalMonitor:
        monitor = await super()._thermal()
        monitor.publish = self.observer.observe
        return monitor

    observer: TrialThermal


def snapshot(queue: Queue, job: Job, started: float) -> dict[str, Any]:
    return {
        "at_ms": round((monotonic() - started) * 1000),
        "job": job.eta.model_dump(),
        "queue": queue.status().eta.model_dump(),
        "progress": job.progress.model_dump(),
        "performance": job.performance.model_dump(),
    }


async def main(binary: Path, games: list[str]) -> None:
    binary = binary.resolve(strict=True)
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
    with TemporaryDirectory(prefix="chess-forge-eta-") as directory:
        work = Path(directory)
        path = work / "eta.sqlite3"
        db = create_database_engine(path)
        migrate_database(db, path)
        initialize(db)
        gate = RestoreGate()
        engines = Engines(EngineStore(db), work, gate, Releases())
        store = AnalysisStore(GameStore(db), gate)
        queue = Queue(store)
        worker = ObservedWorker(queue, engines, CriticalExecutor(store))
        try:
            profile = uuid4()
            with write_transaction(db) as connection:
                connection.execute(
                    text(
                        "INSERT INTO user_profile (id, slot, display_name) "
                        "VALUES (:id, 1, 'Player')"
                    ),
                    {"id": profile.hex},
                )
                engines.store.activate(connection, installation)
            engines.resource_store.save_settings(
                Settings(profile="custom", threads=1, hash_mib=HASH_MIB)
            )
            for game_id, game in zip(games, add_games(store, tuple(games), profile), strict=True):
                with engines.reserve_analysis() as owner:
                    spec = await prepare_request(game.id, 0, engines, owner)
                source = store.source_fingerprint(game.id)
                for fresh in (True, False):
                    await engines.analysis.close()
                    worker.observer = TrialThermal()
                    started = monotonic()
                    job = queue.enqueue_standard(spec, source, fresh=fresh)
                    snapshots: dict[str, Any] = {}

                    job = queue.get(job.run.id)
                    snapshots["admission"] = snapshot(queue, job, started)
                    async with asyncio.timeout(900):
                        while job.status == "queued":
                            await worker.tick()
                            job = queue.get(job.run.id)
                            if job.status != "queued":
                                break
                            if job.progress.standard.completed == (len(game.moves) + 1) // 2:
                                snapshots["standard_midpoint"] = snapshot(queue, job, started)
                            if job.progress.critical and job.progress.critical.total is not None:
                                if "critical_selected" not in snapshots:
                                    snapshots["critical_selected"] = snapshot(queue, job, started)
                            await asyncio.sleep(POLL_SECONDS)
                    elapsed = monotonic() - started
                    assert job.status == "completed", job.reason
                    assert job.run.coverage.moves_recorded == len(game.moves)
                    print(
                        json.dumps(
                            {
                                "game": game_id,
                                "plies": len(game.moves),
                                "fresh": fresh,
                                "sha256": installation.sha256,
                                "configuration": spec.configuration.model_dump(),
                                "elapsed_ms": round(elapsed * 1000),
                                "samples": snapshots,
                                "performance": job.performance.model_dump(),
                                "reuse": job.reuse.model_dump(),
                                "thermal": dict(worker.observer.samples),
                                "minimum_stop_margin_c": worker.observer.minimum_margin,
                            }
                        ),
                        flush=True,
                    )
            store.validate_snapshot()
            queue.validate_snapshot()
        finally:
            await engines.close()
            db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("games", nargs="+")
    args = parser.parse_args()
    asyncio.run(main(args.binary, args.games))
