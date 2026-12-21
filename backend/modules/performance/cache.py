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
from threading import Lock
from typing import Any
from uuid import UUID

from backend.modules.analysis.revisions import AnalyticsRevisions, AnalyticsStamp, snapshot_stamp
from backend.modules.performance import report
from backend.modules.performance.corpus import (
    PerformanceFilters,
    identifier,
    performance_scope,
    read_corpus,
    read_game_evidence,
)
from backend.modules.performance.parallel import lower_priority, prepare_batch
from backend.modules.weakness.engine import coaching_observations, prepare_coaching_game

CACHE_BYTES = 32 * 1024 * 1024
CACHE_ENTRIES = 8
PARALLEL_MIN_GAMES = 96
REPLAY_BATCH_SIZE = 24


def replay_workers() -> int:
    # Spare a CPU for the app on small machines and cap background replay on larger hosts.
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    return min(6, max(1, cpus - 1))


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


@dataclass
class CachedReport:
    body: bytes
    manifest_id: str | None
    games: dict[str, EvidencePointer]
    depth: int | None
    stamp: AnalyticsStamp
    filters: PerformanceFilters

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
        self._revisions = AnalyticsRevisions(database)
        self._version = report.VERSION
        self._entries: OrderedDict[str, CachedReport] = OrderedDict()
        self._bytes = 0
        self._pool: ProcessPoolExecutor | None = None
        self._workers = replay_workers()

    def _clear(self) -> None:
        self._entries.clear()
        self._bytes = 0

    def reset(self) -> None:
        with self._lock:
            self._clear()
            self._revisions.reset()

    def close(self) -> None:
        self.reset()
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def _prepare(
        self, filters: PerformanceFilters, before: AnalyticsStamp, *, coaching: bool = False
    ) -> dict[str, Any]:
        tiers: dict[str, Any] = {}
        prepare = prepare_coaching_game if coaching else report.prepare_game

        def serial(*, defer_at: int | None = None) -> dict[str, Any]:
            return read_corpus(
                self.database,
                filters,
                prepare=lambda game, dimensions: prepare(game, dimensions, tiers),
                defer_replay_at=defer_at,
                include_inventory=not coaching,
                capture=lambda db: snapshot_stamp(
                    db, lambda reader: performance_scope(reader, filters), before.epoch
                ),
            )

        corpus = serial(defer_at=PARALLEL_MIN_GAMES if self._workers > 1 else None)
        if corpus.get("deferred_replay"):
            captured = corpus["stamp"]
            group = corpus["cohorts"][corpus["selected_cohort"]]
            jobs = (
                (
                    self.database,
                    list(batch),
                    corpus["selected_depth"],
                    group["dimensions"],
                    coaching,
                )
                for batch in batched(corpus["games"], REPLAY_BATCH_SIZE)
            )
            if self._pool is None:
                self._pool = ProcessPoolExecutor(
                    max_workers=self._workers,
                    mp_context=get_context("spawn"),
                    initializer=lower_priority,
                )
            latest = captured
            changed = False
            try:
                samples = []
                for wave in batched(jobs, 4 * self._workers if coaching else min(4, self._workers)):
                    for batch in self._pool.map(prepare_batch, wave):
                        if batch is None:
                            changed = True
                            continue
                        batch_samples, batch_tiers = batch
                        samples.extend(batch_samples)
                        tiers.update(batch_tiers)
                    with self._lock:
                        latest = self._observe(filters, latest)
                    if changed or latest != captured:
                        break
            except BrokenProcessPool:
                self._pool.shutdown(cancel_futures=True)
                self._pool = None
                self._workers = 1
                with self._lock:
                    latest = self._observe(filters, latest)
            if self._workers == 1 or changed or latest != captured:
                # Every replay must use the revisions captured with the selected roster.
                tiers.clear()
                corpus = serial()
            else:
                corpus["games"] = samples
        corpus["verification_tiers"] = tiers
        return corpus

    def _observe(
        self, filters: PerformanceFilters, previous: AnalyticsStamp | None = None
    ) -> AnalyticsStamp:
        if self._version != report.VERSION:
            self._clear()
            self._revisions.reset()
            self._version = report.VERSION
        return self._revisions.observe(lambda db: performance_scope(db, filters), previous)

    @staticmethod
    def _key(filters: PerformanceFilters) -> str:
        return filters.model_dump_json(exclude={"evidence_game"})

    def _lookup(self, key: str) -> CachedReport | None:
        entry = self._entries.get(key)
        if entry is not None:
            observed = self._observe(entry.filters, entry.stamp)
            if observed != entry.stamp:
                if key in self._entries:
                    self._bytes -= self._entries.pop(key).cost
                return None
            entry.stamp = observed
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

    def get_report(
        self, filters: PerformanceFilters, *, coaching: bool = False
    ) -> tuple[bytes, str]:
        key = f"coaching:{self._key(filters)}" if coaching else self._key(filters)
        with self._lock:
            if entry := self._lookup(key):
                return entry.body, "hit"
        # One cold calculation at a time; hits and detail lookups only use the short lock.
        with self._build_lock:
            with self._lock:
                if entry := self._lookup(key):
                    return entry.body, "hit"
                before = self._observe(filters)
            corpus = self._prepare(filters, before, coaching=coaching)
            data = report.performance_report(corpus, filters, coaching=coaching)
            if coaching and data.get("current") is not None:
                data["weakness_observations"] = coaching_observations(corpus["games"])
            stamp = corpus["stamp"]
            if manifest := data.get("manifest_id"):
                data["manifest_id"] = identifier((manifest, stamp.signature, stamp.epoch))
            games: dict[str, EvidencePointer] = {}
            for window in ("current", "prior"):
                if sample := data.get(window):
                    boundary = sample.pop("concentration_boundary", None)
                    for index, game in enumerate(sample.get("games", ())):
                        games[game["id"]] = EvidencePointer(game["run_id"], window, boundary, index)
            for window, sample in data.get("source_results", {}).items():
                for index, game in enumerate(sample.get("games", ())):
                    games.setdefault(game["id"], EvidencePointer(None, window, None, index))
            entry = CachedReport(
                encode(data),
                data.get("manifest_id"),
                games,
                corpus.get("selected_depth"),
                stamp,
                filters,
            )
            with self._lock:
                observed = self._observe(filters, entry.stamp)
                if observed == entry.stamp and self._remember(key, entry):
                    entry.stamp = observed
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
            stamp = entry.stamp
            pointer = entry.games.get(game_id.hex)
            if pointer is None:
                raise GameOutsideReport
        game = read_game_evidence(self.database, game_id.hex, pointer.run_id, entry.depth)
        with self._lock:
            if game is None or self._observe(entry.filters, stamp) != stamp:
                raise ReportUnavailable
        evidence = report.render_evidence(
            report.sample_game(game, False, True, {}), pointer.boundary
        )
        if filters is not None:
            # Backward-compatible response shape. No corpus read or resampling.
            result = json.loads(entry.body)
            window = result[pointer.window]
            if (
                pointer.index >= len(window["games"])
                or window["games"][pointer.index]["id"] != game_id.hex
            ):
                window = result["source_results"][pointer.window]
            window["games"][pointer.index]["evidence"] = evidence
            return dict(result)
        return {
            "manifest_id": entry.manifest_id,
            "game_id": game_id.hex,
            "run_id": pointer.run_id,
            "window": pointer.window,
            "evidence": evidence,
        }
