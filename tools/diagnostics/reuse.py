"""Measure cold and reused production analysis in separate disposable databases."""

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
from backend.modules.analysis.models import RunEvidence
from backend.modules.analysis.queue import Queue
from backend.modules.analysis.standard import prepare_request
from backend.modules.analysis.store import AnalysisStore
from backend.modules.engines.binary import fingerprint, validate_uci
from backend.modules.engines.releases import Releases
from backend.modules.engines.resources import Settings
from backend.modules.engines.service import Engines
from backend.modules.engines.store import EngineStore, Installation
from backend.modules.games.store import GameStore
from tools.diagnostics.resources import HASH_MIB, TrialThermal, TrialWorker, add_games


def analytical_results(evidence: RunEvidence) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    positions = {item.id: (item.position_index, item.purpose) for item in evidence.positions}
    moves = []
    for move in evidence.moves:
        fields = move.model_dump()
        for key in ("before_id", "after_id", "verification_id", "verification_reference_id"):
            fields[key] = positions.get(fields[key])
        moves.append(fields)
    candidates = []
    critical = {item.id: item for item in evidence.critical}
    for candidate in evidence.critical:
        fields = candidate.model_dump(exclude={"id", "supersedes_id"})
        for key in ("position_id", "verification_id", "verification_reference_id"):
            fields[key] = positions.get(fields[key])
        parent = critical.get(candidate.supersedes_id) if candidate.supersedes_id else None
        fields["supersedes"] = (parent.move_ply, parent.flag, parent.provenance) if parent else None
        candidates.append(fields)
    return moves, sorted(
        candidates, key=lambda item: (item["position_index"], item["supersedes"] is not None)
    )


async def measure(binary: Path, installation: Installation, game_id: str) -> dict[str, Any]:
    with TemporaryDirectory(prefix="chess-forge-reuse-") as directory:
        work = Path(directory)
        path = work / "reuse.sqlite3"
        db = create_database_engine(path)
        migrate_database(db, path)
        initialize(db)
        gate = RestoreGate()
        engines = Engines(EngineStore(db), work, gate, Releases())
        store = AnalysisStore(GameStore(db), gate)
        queue = Queue(store)
        monitor = TrialThermal()
        worker = TrialWorker(queue, engines, monitor, cooling=True)
        searches = 0
        search = engines.analysis.run

        async def counted(*args: Any, **kwargs: Any) -> Any:
            nonlocal searches
            searches += 1
            return await search(*args, **kwargs)

        engines.analysis.run = counted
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
            (game,) = add_games(store, (game_id,), profile)
            with engines.reserve_analysis() as owner:
                spec = await prepare_request(game.id, 0, engines, owner)
            fingerprint_at_admission = store.source_fingerprint(game.id)
            measurements = []
            evidence = []
            for _ in range(2):
                await engines.analysis.close()
                searches = 0
                start = monotonic()
                job = queue.enqueue_standard(spec, fingerprint_at_admission)
                async with asyncio.timeout(900):
                    while job.status in {"queued", "running"}:
                        await worker.tick()
                        job = queue.get(job.run.id)
                elapsed = monotonic() - start
                assert job.status == "completed", job.reason
                assert job.run.coverage.moves_recorded == len(game.moves)
                assert job.run.coverage.positions_recorded == len(game.moves) + 1
                assert searches == job.reuse.misses
                record = store.read(job.run.id)
                assert record is not None
                evidence.append(record)
                measurements.append(
                    {"elapsed_s": round(elapsed, 3), "searches": searches, **job.reuse.model_dump()}
                )
            original = {item.id: item for item in evidence[0].positions}
            eligible = {
                item.search_identity
                for item in original.values()
                if item.eligibility == "eligible" and item.search_protocol is not None
            }
            for item in evidence[1].positions:
                if item.search_identity in eligible and item.search_protocol is not None:
                    assert item.reuse_origin is not None
                if item.reuse_origin is not None:
                    prior = original[item.reuse_origin.position_id]
                    assert item.reuse_origin.run_id == prior.run_id
                    assert (item.search_identity, item.lines, item.duration_ms) == (
                        prior.search_identity,
                        prior.lines,
                        prior.duration_ms,
                    )
            store.validate_snapshot()
            queue.validate_snapshot()
            return {
                "game": game_id,
                "plies": len(game.moves),
                "binary": binary.name,
                "sha256": installation.sha256,
                "configuration": spec.configuration.model_dump(),
                "cold": measurements[0],
                "reused": measurements[1],
                "wall_s_saved": round(
                    measurements[0]["elapsed_s"] - measurements[1]["elapsed_s"], 3
                ),
                "analytical_results_equal": analytical_results(evidence[0])
                == analytical_results(evidence[1]),
                "thermal_samples": dict(monitor.samples),
                "cooldowns": len(worker.cooling_intervals),
            }
        finally:
            await engines.close()
            db.dispose()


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
    for game in games:
        print(json.dumps(await measure(binary, installation, game)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("games", nargs="+")
    args = parser.parse_args()
    asyncio.run(main(args.binary, args.games))
