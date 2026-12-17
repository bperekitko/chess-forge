"""Bounded in-process reports tied to a committed database generation."""

import json
import os
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from itertools import batched
from multiprocessing import get_context
from pathlib import Path
from sqlite3 import Connection, connect
from threading import Lock
from typing import Any
from uuid import UUID

from backend.modules.performance import report
from backend.modules.performance.corpus import PerformanceFilters, read_corpus, read_game_evidence
from backend.modules.performance.parallel import lower_priority, prepare_batch

CACHE_BYTES = 32 * 1024 * 1024
CACHE_ENTRIES = 8
PARALLEL_MIN_GAMES = 96
REPLAY_BATCH_SIZE = 24


def replay_workers() -> int:
    # Spare a CPU for the app on small machines and cap background replay on larger hosts.
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    return min(4, max(1, cpus - 1))


class ReportUnavailable(Exception):
    """The report must be loaded again before opening its evidence."""


class GameOutsideReport(Exception):
    """The cached report did not include this game."""


@dataclass(frozen=True)
class EvidencePointer:
    run_id: str | None
    window: str
    boundary: tuple[int, str, int] | None
    index: int


@dataclass(frozen=True)
class CachedReport:
    body: bytes
    manifest_id: str | None
    games: dict[str, EvidencePointer]
    depth: int | None
    generation: int

    @property
    def cost(self) -> int:
        # Count the UTF-8 body plus conservatively estimated index/object overhead.
        return len(self.body) + len(self.games) * 512 + 2048


def encode(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


class PerformanceCache:
    def __init__(
        self, database: Path, *, max_bytes: int = CACHE_BYTES, max_entries: int = CACHE_ENTRIES
    ) -> None:
        self.database = database
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self._lock = Lock()
        self._build_lock = Lock()
        self._watch: Connection | None = None
        self._file: tuple[int, int] | None = None
        self._version: tuple[int, str] | None = None
        self._generation = 0
        self._entries: OrderedDict[str, CachedReport] = OrderedDict()
        self._bytes = 0
        self._pool: ProcessPoolExecutor | None = None
        self._workers = replay_workers()

    def _clear(self) -> None:
        self._generation += 1
        self._entries.clear()
        self._bytes = 0

    def reset(self) -> None:
        with self._lock:
            self._clear()
            if self._watch is not None:
                self._watch.close()
                self._watch = None
            self._version = None

    def close(self) -> None:
        self.reset()
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def _prepare(self, filters: PerformanceFilters, generation: int) -> tuple[dict[str, Any], int]:
        tiers: dict[str, Any] = {}

        def serial(*, defer_at: int | None = None) -> dict[str, Any]:
            return read_corpus(
                self.database,
                filters,
                prepare=lambda game, dimensions: report.prepare_game(game, dimensions, tiers),
                defer_replay_at=defer_at,
            )

        corpus = serial(defer_at=PARALLEL_MIN_GAMES if self._workers > 1 else None)
        if corpus.get("deferred_replay"):
            group = next(iter(corpus["cohorts"].values()))
            jobs = (
                (self.database, list(batch), filters.attained_depth, group["dimensions"])
                for batch in batched(corpus["games"], REPLAY_BATCH_SIZE)
            )
            if self._pool is None:
                self._pool = ProcessPoolExecutor(
                    max_workers=self._workers,
                    mp_context=get_context("spawn"),
                    initializer=lower_priority,
                )
            latest = generation
            try:
                samples = []
                for wave in batched(jobs, 4 * self._workers):
                    for batch_samples, batch_tiers in self._pool.map(prepare_batch, wave):
                        samples.extend(batch_samples)
                        tiers.update(batch_tiers)
                    with self._lock:
                        latest = self._refresh()
                    if latest != generation:
                        break
            except BrokenProcessPool:
                self._pool.shutdown(cancel_futures=True)
                self._pool = None
                self._workers = 1
                with self._lock:
                    latest = self._refresh()
            if self._workers == 1 or latest != generation:
                # The worker snapshots must all belong to the same committed generation.
                tiers.clear()
                generation = latest
                corpus = serial()
            else:
                corpus["games"] = samples
        corpus["verification_tiers"] = tiers
        return corpus, generation

    def _refresh(self) -> int:
        stat = self.database.stat()
        file = stat.st_dev, stat.st_ino
        if self._watch is None or self._file != file:
            if self._watch is not None:
                self._watch.close()
            self._watch = connect(
                self.database.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False
            )
            self._file = file
            self._version = None
        # The cookie is meaningful only on the same connection. No read transaction is held.
        version = self._watch.execute("PRAGMA data_version").fetchone()[0], report.VERSION
        if self._version != version:
            self._clear()
            self._version = version
        return self._generation

    @staticmethod
    def _key(filters: PerformanceFilters) -> str:
        return filters.model_dump_json(exclude={"evidence_game"})

    def _lookup(self, key: str) -> CachedReport | None:
        entry = self._entries.get(key)
        if entry is not None:
            self._entries.move_to_end(key)
        return entry

    def _remember(self, key: str, entry: CachedReport) -> bool:
        if entry.cost > self.max_bytes or self.max_entries < 1:
            return False
        while self._entries and (
            self._bytes + entry.cost > self.max_bytes or len(self._entries) >= self.max_entries
        ):
            _, removed = self._entries.popitem(last=False)
            self._bytes -= removed.cost
        self._entries[key] = entry
        self._bytes += entry.cost
        return True

    def get_report(self, filters: PerformanceFilters) -> tuple[bytes, str]:
        key = self._key(filters)
        with self._lock:
            self._refresh()
            if entry := self._lookup(key):
                return entry.body, "hit"
        # One cold calculation at a time; hits and detail lookups only use the short lock.
        with self._build_lock:
            with self._lock:
                generation = self._refresh()
                if entry := self._lookup(key):
                    return entry.body, "hit"
            corpus, generation = self._prepare(filters, generation)
            data = report.performance_report(corpus, filters)
            games: dict[str, EvidencePointer] = {}
            for window in ("current", "prior"):
                if sample := data.get(window):
                    boundary = sample.pop("concentration_boundary")
                    for index, game in enumerate(sample["games"]):
                        games[game["id"]] = EvidencePointer(game["run_id"], window, boundary, index)
            entry = CachedReport(
                encode(data), data.get("manifest_id"), games, filters.attained_depth, generation
            )
            with self._lock:
                if self._refresh() == generation and self._remember(key, entry):
                    return entry.body, "miss"
            # A coherent but superseded read snapshot can be served without opening its evidence.
            return entry.body, "uncached"

    def get_detail(
        self,
        game_id: UUID,
        *,
        filters: PerformanceFilters | None = None,
        manifest_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._refresh()
            key = (
                self._key(filters)
                if filters is not None
                else next(
                    (
                        key
                        for key, result in reversed(self._entries.items())
                        if result.manifest_id == manifest_id
                    ),
                    None,
                )
            )
            entry = self._lookup(key) if key is not None else None
            if entry is None:
                raise ReportUnavailable
            pointer = entry.games.get(game_id.hex)
            if pointer is None:
                raise GameOutsideReport
        game = read_game_evidence(self.database, game_id.hex, pointer.run_id, entry.depth)
        with self._lock:
            if game is None or self._refresh() != entry.generation:
                raise ReportUnavailable
        evidence = report.render_evidence(
            report.sample_game(game, False, True, {}), pointer.boundary
        )
        if filters is not None:
            # Backward-compatible response shape. No corpus read or resampling.
            result = json.loads(entry.body)
            result[pointer.window]["games"][pointer.index]["evidence"] = evidence
            return dict(result)
        return {
            "manifest_id": entry.manifest_id,
            "game_id": game_id.hex,
            "run_id": pointer.run_id,
            "window": pointer.window,
            "evidence": evidence,
        }
