"""Persistent scheduling and atomic publication of analysis steps."""

from collections.abc import Callable
from time import monotonic_ns, time_ns
from typing import Annotated, Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from pydantic import Field, JsonValue, PrivateAttr

from backend.database.connection import write_transaction
from backend.modules.analysis.critical_state import METHODOLOGY, SEARCH_MS, CriticalCheckpoint
from backend.modules.analysis.models import (
    AnalysisRun,
    CriticalEvidence,
    EvidenceBatch,
    Lifecycle,
    MoveVerification,
    RunRequest,
    RunSpec,
    RunSummary,
    canonical_digest,
)
from backend.modules.analysis.overview import GameIdentity
from backend.modules.analysis.performance import (
    HISTORY_LIMIT,
    ZERO,
    Estimate,
    Performance,
    PhaseProgress,
    PhaseTiming,
    Profile,
    Progress,
    TimeRange,
    Timing,
    performance_key,
    remaining,
)
from backend.modules.analysis.store import AnalysisError, AnalysisStore
from backend.modules.engines.io import disk
from backend.modules.games.models import GameRecord

RUNNABLE = ("queued", "running")

Status = Literal["queued", "running", "paused", "completed", "failed", "cancelled"]
Action = Literal["pause", "resume", "cancel", "priority", "retry", "reanalyze"]
Priority = Annotated[int, Field(ge=-100, le=100)]
ACTIVE: tuple[Status, ...] = ("queued", "running", "paused")
FINAL: tuple[Status, ...] = ("completed", "failed", "cancelled")


def now_ms() -> int:
    return time_ns() // 1_000_000


class RequestSpec(RunRequest):
    game_id: Annotated[UUID, Field(strict=False)]
    priority: Priority = 0


class Work(GameRecord):
    _search_reserved: bool = PrivateAttr(default=False)
    _active_search_ms: int | None = PrivateAttr(default=None)
    _timing: Timing = PrivateAttr(default_factory=Timing)
    sequence: int
    standard_total: int | None = Field(default=None, exclude=True)
    run: AnalysisRun
    status: Status
    priority: Priority
    fresh: bool = False
    committed_steps: int
    checkpoint: JsonValue
    reason: str | None
    updated_at_ms: int

    @property
    def timing(self) -> Timing:
        return self._timing

    def record_search_wall_time(self, elapsed_ms: float) -> None:
        self.timing.search_ms += elapsed_ms

    async def read_database[T](self, read: Callable[[], T]) -> T:
        start = monotonic_ns()
        try:
            return await disk(read)
        finally:
            self.timing.database_ms += (monotonic_ns() - start) / 1e6

    @property
    def search_reserved(self) -> bool:
        return self._search_reserved

    def record_search_time(self, active_ms: int) -> None:
        self._active_search_ms = active_ms

    @property
    def active_search_ms(self) -> int | None:
        return self._active_search_ms


class ReuseMetrics(GameRecord):
    hits: int
    misses: int
    avoided_searches: int
    avoided_search_ms: int
    lookup_ms: float
    net_search_ms: float


class Job(Work):
    run: RunSummary
    reuse: ReuseMetrics
    progress: Progress
    performance: Performance
    eta: Estimate = Field(default_factory=Estimate)


class ListedJob(Job):
    game: GameIdentity


class QueueStatus(GameRecord):
    paused: bool
    counts: dict[Status, int]
    eta: Estimate = Field(default_factory=Estimate)


class Step(GameRecord):
    checkpoint: JsonValue
    evidence: EvidenceBatch = Field(default_factory=EvidenceBatch)
    completed: bool = False


class Queue:
    def __init__(self, store: AnalysisStore) -> None:
        self.store = store
        self.engine = store.engine
        self.jobs = sa.Table(
            "analysis_job",
            sa.MetaData(),
            sa.Column("run_id", sa.Uuid),
            sa.Column("game_id", sa.Uuid),
            sa.Column("lease", sa.Uuid),
            sa.Column("mutation_id", sa.Uuid),
            sa.Column("checkpoint", sa.JSON(none_as_null=True)),
            autoload_with=self.engine,
            resolve_fks=False,
        )

        self.controls = sa.Table("analysis_queue_control", sa.MetaData(), autoload_with=self.engine)

    def _paused(self, db: sa.Connection) -> bool:
        return bool(db.execute(sa.select(self.controls.c.paused)).scalar_one())

    def _status(self, db: sa.Connection) -> QueueStatus:
        status = self.jobs.c.status
        counts = dict.fromkeys((*ACTIVE, *FINAL), 0)
        for state, count in db.execute(sa.select(status, sa.func.count()).group_by(status)):
            counts[state] = count
        paused = self._paused(db)
        _, estimate = self._scheduled(db, paused)
        return QueueStatus(paused=paused, counts=counts, eta=estimate)

    def status(self) -> QueueStatus:
        with self.engine.connect() as db:
            return self._status(db)

    def set_paused(self, paused: bool) -> QueueStatus:
        with write_transaction(self.engine) as db:
            db.execute(self.controls.update().values(paused=paused))
            if paused:
                self._requeue_running(db, "queue_paused")
            return self._status(db)

    @staticmethod
    def _performance(row: sa.RowMapping) -> Performance:
        return Performance.model_validate(row.get("performance") or {})

    @staticmethod
    def _progress(row: sa.RowMapping, methodology: str, total: int | None) -> Progress:
        checkpoint = row.checkpoint
        critical = None
        if methodology == METHODOLOGY:
            critical = PhaseProgress()
            if isinstance(checkpoint, dict):
                state = CriticalCheckpoint.model_validate(checkpoint, strict=False)
                critical = PhaseProgress(completed=state.cursor, total=len(state.candidates))
        done = min(row.committed_steps, total) if total is not None else row.committed_steps
        if row.status == "completed" and total is not None:
            done = total
        return Progress(
            phase=(
                "finished"
                if row.status in FINAL
                else "critical"
                if critical is not None and done == total
                else "standard"
            ),
            standard=PhaseProgress(completed=done, total=total),
            critical=critical,
        )

    def _profiles(self, db: sa.Connection, key: str) -> list[Profile]:
        jobs = self.jobs.c
        rows = db.execute(
            sa.select(jobs.standard_total, jobs.checkpoint, jobs.performance, jobs.committed_steps)
            .where(jobs.performance_key == key, jobs.status == "completed")
            .order_by(jobs.sequence.desc())
            .limit(HISTORY_LIMIT)
        ).mappings()
        profiles = []
        for row in rows:
            timing = self._performance(row)
            if (
                timing.standard.steps != row.standard_total
                or timing.standard.steps + timing.critical.steps != row.committed_steps
            ):
                continue
            profiles.append(
                Profile(
                    standard_total=row.standard_total,
                    candidates=len(row.checkpoint.get("candidates", ()))
                    if isinstance(row.checkpoint, dict)
                    and row.checkpoint.get("phase") == "critical"
                    else 0,
                    timing=timing,
                )
            )
        return profiles

    def _own_estimate(
        self,
        db: sa.Connection,
        row: sa.RowMapping,
        methodology: str,
        history: dict[str, list[Profile]],
        *,
        scheduled: bool,
    ) -> Estimate:
        if "performance_key" not in row:
            return Estimate()
        key = row.performance_key
        if key is None:
            work = self._work(db, self._row(db, row.run_id))
            key = performance_key(work.run, work.fresh)
        if key not in history:
            history[key] = self._profiles(db, key)
        return remaining(
            self._progress(row, methodology, row.standard_total),
            self._performance(row),
            history[key],
            scheduled=scheduled,
        )

    def _scheduled(
        self, db: sa.Connection, paused: bool, targets: list[sa.RowMapping] | None = None
    ) -> tuple[dict[UUID, Estimate], Estimate]:
        jobs = self.jobs.c
        columns = self.store.runs.c
        query = (
            sa.select(
                self.jobs.c.run_id,
                jobs.status,
                jobs.checkpoint,
                jobs.committed_steps,
                columns.methodology_version,
                *(
                    jobs[name]
                    for name in ("standard_total", "performance", "performance_key")
                    if name in jobs
                ),
            )
            .join(self.store.runs, columns.id == jobs.run_id)
            .where(jobs.status.in_(RUNNABLE))
            .order_by(jobs.priority.desc(), jobs.sequence)
        )
        requested: set[UUID] = set()
        if targets is not None:
            runnable = [row for row in targets if row.status in RUNNABLE]
            if paused or not runnable:
                return {}, Estimate()
            requested = {row.run_id for row in runnable}
            last = max(runnable, key=lambda row: (-row.priority, row.sequence))
            query = query.where(
                (jobs.priority > last.priority)
                | ((jobs.priority == last.priority) & (jobs.sequence <= last.sequence))
            )

        history: dict[str, list[Profile]] = {}
        unstarted: dict[tuple[str, str, int], Estimate] = {}
        estimates: dict[UUID, Estimate] = {}
        active: TimeRange | None = ZERO
        elapsed = None if paused else ZERO
        with db.execute(query) as result:
            for row in result.mappings():
                key = None
                if (
                    row.get("performance_key")
                    and not row.committed_steps
                    and row.checkpoint is None
                    and row.get("performance") is None
                ):
                    key = (row.performance_key, row.methodology_version, row.standard_total)
                estimate = unstarted.get(key) if key is not None else None
                if estimate is None:
                    estimate = self._own_estimate(
                        db, row, row.methodology_version, history, scheduled=not paused
                    )
                    if key is not None:
                        unstarted[key] = estimate
                active = (
                    active + estimate.active
                    if active is not None and estimate.active is not None
                    else None
                )
                elapsed = (
                    elapsed + estimate.elapsed
                    if elapsed is not None and estimate.elapsed is not None
                    else None
                )
                if row.run_id in requested:
                    estimates[row.run_id] = Estimate(active=estimate.active, elapsed=elapsed)
                # Once the prefix is unknown, remaining target rows only need their own ETA.
                if elapsed is None and (targets is not None or active is None):
                    break
        return estimates, Estimate(active=active, elapsed=elapsed)

    def _view(
        self, db: sa.Connection, row: sa.RowMapping, estimates: dict[UUID, Estimate] | None = None
    ) -> Job:
        work = self._work(db, row)
        p = self.store.positions.c
        hits, misses, avoided_ms, lookup_us = 0, 0, 0, 0
        if "reuse_origin" in p:
            looked_up = p.reuse_lookup_us.is_not(None)
            hit = p.reuse_origin.is_not(None)
            hits, misses, avoided_ms, lookup_us = db.execute(
                sa.select(
                    sa.func.count().filter(hit),
                    sa.func.count().filter(looked_up & ~hit),
                    sa.func.coalesce(sa.func.sum(p.duration_ms).filter(hit), 0),
                    sa.func.coalesce(sa.func.sum(p.reuse_lookup_us), 0),
                ).where(p.run_id == work.run.id)
            ).one()
        metrics = ReuseMetrics(
            hits=hits,
            misses=misses,
            avoided_searches=hits,
            avoided_search_ms=avoided_ms,
            lookup_ms=lookup_us / 1000,
            net_search_ms=(avoided_ms * 1000 - lookup_us) / 1000,
        )
        run = self.store._summary(db, work.run)
        if work.status in FINAL:
            eta = Estimate(active=ZERO, elapsed=ZERO) if work.status == "completed" else Estimate()
        elif estimates is not None and work.run.id in estimates:
            eta = estimates[work.run.id]
        else:
            eta = self._own_estimate(db, row, work.run.methodology_version, {}, scheduled=False)
        return Job.model_validate(
            work.model_dump()
            | {
                "run": run,
                "reuse": metrics,
                "progress": self._progress(
                    row, run.methodology_version, run.coverage.moves_total + 1
                ),
                "performance": self._performance(row),
                "eta": eta,
            }
        )

    def _work(self, db: sa.Connection, row: sa.RowMapping) -> Work:
        run = self.store._run(db, row.run_id)
        if run is None:
            raise AnalysisError("The job run is missing.")
        return Work.model_validate(
            {
                **{key: row[key] for key in Work.model_fields if key in row},
                "run": run,
            }
        )

    def _row(self, db: sa.Connection, run_id: UUID) -> sa.RowMapping:
        row = (
            db.execute(self.jobs.select().where(self.jobs.c.run_id == run_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AnalysisError("Analysis job does not exist.")
        return row

    def active_game_jobs(self, game_id: UUID) -> dict[UUID, Status]:
        jobs = self.jobs.c
        with self.engine.connect() as db:
            rows = db.execute(
                sa.select(jobs.run_id, jobs.status).where(
                    jobs.game_id == game_id, jobs.status.in_(ACTIVE)
                )
            )
            return {row.run_id: row.status for row in rows}

    def get(self, run_id: UUID) -> Job:
        with self.engine.connect() as db:
            row = self._row(db, run_id)
            if row.status not in RUNNABLE:
                return self._view(db, row)
            estimates, _ = self._scheduled(db, self._paused(db), [row])
            return self._view(db, row, estimates)

    def resume_candidate(self, run_id: UUID) -> tuple[Job, UUID | None]:
        with self.engine.connect() as db:
            row = self._row(db, run_id)
            return self._view(db, row), row.mutation_id

    def list_jobs(self, after: int, limit: int, *, active_only: bool = False) -> list[ListedJob]:
        jobs = self.jobs.c
        game = self.store.games.games.c
        query = (
            sa.select(self.jobs, game.white_name, game.black_name, game.played_on)
            .join_from(self.jobs, self.store.games.games, jobs.game_id == game.id)
            .where(jobs.sequence > after)
            .order_by(jobs.sequence)
            .limit(limit)
        )
        if active_only:
            query = query.where(jobs.status.in_(ACTIVE))
        with self.engine.connect() as db:
            rows = db.execute(query).mappings().all()
            estimates, _ = self._scheduled(db, self._paused(db), list(rows))
            return [
                ListedJob(
                    **self._view(db, row, estimates).model_dump(),
                    game=GameIdentity(
                        white_name=row.white_name,
                        black_name=row.black_name,
                        played_on=row.played_on.isoformat() if row.played_on else None,
                    ),
                )
                for row in rows
            ]

    def _enqueue(
        self,
        db: sa.Connection,
        spec: RunSpec,
        priority: int,
        *,
        repeat: bool,
        fresh: bool = False,
        expected_source: str | None = None,
    ) -> Job:
        digest = canonical_digest(spec.model_dump(mode="json", exclude={"id", "created_at_ms"}))
        jobs = self.jobs.c
        equivalent = (jobs.game_id == spec.game_id, jobs.equivalence == digest)
        if db.scalar(sa.select(sa.exists().where(*equivalent, jobs.status.in_(ACTIVE)))):
            raise AnalysisError("An equivalent active job already exists.")
        if not repeat:
            runs = self.store.runs.c
            game_runs = sa.select(runs.id).where(runs.game_id == spec.game_id)
            if db.scalar(sa.select(sa.exists().where(*equivalent, jobs.run_id.in_(game_runs)))):
                raise AnalysisError("Use retry or explicit reanalysis for an existing request.")
        run = self.store.create_in(db, spec, expected_source=expected_source)
        created = now_ms()
        performance = {}
        if "performance" in jobs:
            performance = {
                "performance_key": performance_key(spec, fresh),
                "standard_total": run.coverage.moves_total + 1,
                "ready_at_ms": created,
            }
        db.execute(
            self.jobs.insert().values(
                run_id=run.id,
                game_id=run.game_id,
                equivalence=digest,
                status="queued",
                priority=priority,
                **({"fresh": fresh} if fresh or "fresh" in jobs else {}),
                committed_steps=0,
                updated_at_ms=created,
                **performance,
            )
        )
        return self._view(db, self._row(db, run.id))

    def enqueue_standard(
        self, request: RequestSpec, expected_source: str, *, fresh: bool = False
    ) -> Job:
        with write_transaction(self.engine) as db:
            return self._enqueue(
                db,
                self._run_spec(request),
                request.priority,
                repeat=True,
                fresh=fresh,
                expected_source=expected_source,
            )

    def admit_standard_batch(self, requests: list[tuple[RequestSpec, str, bool]]) -> list[Job]:
        jobs = self.jobs.c
        runs = self.store.runs.c
        admitted = []
        with write_transaction(self.engine) as db:
            for request, source, fresh in requests:
                game_id = request.game_id
                try:
                    if db.scalar(
                        sa.select(
                            sa.exists().where(jobs.game_id == game_id, jobs.status.in_(ACTIVE))
                        )
                    ):
                        raise AnalysisError("An active job already exists.")
                    if not fresh and db.scalar(
                        sa.select(
                            sa.exists().where(runs.game_id == game_id, runs.status == "completed")
                        )
                    ):
                        raise AnalysisError("Confirm fresh reanalysis for a completed game.")
                    admitted.append(
                        self._enqueue(
                            db,
                            self._run_spec(request),
                            request.priority,
                            repeat=True,
                            fresh=fresh,
                            expected_source=source,
                        )
                    )
                except AnalysisError as error:
                    raise AnalysisError(f"Game {game_id}: {error}") from None
        return admitted

    @staticmethod
    def _run_spec(request: RequestSpec) -> RunSpec:
        return RunSpec.model_validate(
            request.model_dump(exclude={"priority"}) | {"created_at_ms": now_ms()}
        )

    def enqueue(self, requests: list[RequestSpec]) -> list[Job]:
        with write_transaction(self.engine) as db:
            return [
                self._enqueue(
                    db,
                    self._run_spec(item),
                    item.priority,
                    repeat=False,
                )
                for item in requests
            ]

    def _close_waiting(self, row: sa.RowMapping) -> dict[str, object]:
        if (ready := row.get("ready_at_ms")) is None:
            return {}
        timing = self._performance(row)
        timing.waiting_ms += max(0, now_ms() - ready)
        return {"ready_at_ms": None, "performance": timing.model_dump(mode="json")}

    def _update(self, db: sa.Connection, run_id: UUID, **values: object) -> None:
        if values.get("status") == "queued" and "ready_at_ms" in self.jobs.c:
            values["ready_at_ms"] = now_ms()
        db.execute(
            self.jobs.update()
            .where(self.jobs.c.run_id == run_id)
            .values(updated_at_ms=now_ms(), mutation_id=uuid4(), **values)
        )

    def change(
        self,
        run_id: UUID,
        action: Action,
        priority: Priority | None,
        *,
        approved: tuple[Job, UUID | None] | None = None,
    ) -> Job:
        with write_transaction(self.engine) as db:
            row = self._row(db, run_id)
            view = self._view(db, row)
            if action == "priority" and row.status in ACTIVE and priority is not None:
                self._update(db, run_id, priority=priority)
            elif action == "pause" and row.status in ("queued", "running"):
                self._update(
                    db,
                    run_id,
                    status="paused",
                    reason="user",
                    lease=None,
                    **self._close_waiting(row),
                )
            elif (
                action == "resume"
                and row.status == "paused"
                and approved is not None
                and approved[0].run.id == run_id
                and approved[1] == row.mutation_id
            ):
                self._update(db, run_id, status="queued", reason=None, lease=None)
            elif action == "cancel" and row.status in ACTIVE:
                self._finish(
                    db,
                    self._work(db, row),
                    "cancelled",
                    "Cancelled by user.",
                    **self._close_waiting(row),
                )
            elif (action == "retry" and row.status == "failed") or (
                action == "reanalyze" and row.status in FINAL
            ):
                spec = RunSpec.model_validate(
                    view.run.model_dump(include=set(RunSpec.model_fields))
                    | {"id": uuid4(), "created_at_ms": now_ms()}
                )
                return self._enqueue(
                    db, spec, row.priority, repeat=True, fresh=action == "reanalyze" or view.fresh
                )
            else:
                raise AnalysisError("This operation is unavailable in the current job state.")
            return self._view(db, self._row(db, run_id))

    def _finish(
        self,
        db: sa.Connection,
        job: Work,
        status: Literal["failed", "cancelled"],
        reason: str,
        **waiting: object,
    ) -> None:
        candidates: list[CriticalEvidence] = []
        verifications: list[MoveVerification] = []
        if job.run.methodology_version == METHODOLOGY and isinstance(job.checkpoint, dict):
            checkpoint = CriticalCheckpoint.model_validate(job.checkpoint, strict=False)
            skipped = set(checkpoint.preliminary_ids[checkpoint.cursor :])
            evidence = self.store._read_run(db, job.run)
            moves = {move.ply: move for move in evidence.moves}
            for candidate in evidence.critical:
                if candidate.id not in skipped or candidate.move_ply is None:
                    continue
                move = moves[candidate.move_ply]
                outcome = f"job_{status}"
                candidates.append(
                    CriticalEvidence.model_validate(
                        candidate.model_dump()
                        | {
                            "id": uuid4(),
                            "supersedes_id": candidate.id,
                            "verification_status": "unresolved",
                            "reason": outcome,
                        }
                    )
                )
                if move.verification_status == "pending":
                    verifications.append(
                        MoveVerification(
                            ply=move.ply,
                            verification_status="unresolved",
                            unresolved_reason=outcome,
                        )
                    )
        self.store.apply_in(
            db,
            job.run.id,
            EvidenceBatch(
                critical=candidates,
                verifications=verifications,
                lifecycle=Lifecycle(
                    status=status,
                    completed_at_ms=max(now_ms(), job.run.started_at_ms or job.run.created_at_ms),
                    failure=reason if status == "failed" else None,
                    incomplete_reason=reason,
                ),
            ),
        )
        self._update(db, job.run.id, status=status, reason=reason, lease=None, **waiting)

    def _requeue_running(self, db: sa.Connection, reason: str) -> None:
        db.execute(
            self.jobs.update()
            .where(self.jobs.c.status == "running")
            .values(
                status="queued",
                lease=None,
                reason=reason,
                updated_at_ms=now_ms(),
                mutation_id=uuid4(),
                **({"ready_at_ms": now_ms()} if "ready_at_ms" in self.jobs.c else {}),
            )
        )

    def recover(self) -> None:
        with write_transaction(self.engine) as db:
            self._requeue_running(db, "interrupted")

    def has_queued_work(self) -> bool:
        with self.engine.connect() as db:
            return bool(
                not self._paused(db)
                and db.scalar(sa.select(sa.exists().where(self.jobs.c.status == "queued")))
            )

    def claim(self, lease: UUID) -> Work | None:
        with write_transaction(self.engine) as db:
            cols = self.jobs.c
            if self._paused(db) or db.scalar(
                sa.select(sa.exists().where(cols.status == "running"))
            ):
                return None
            row = (
                db.execute(
                    self.jobs.select()
                    .where(cols.status == "queued")
                    .order_by(
                        cols.priority.desc(),
                        cols.sequence,
                    )
                    .limit(1)
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            checkpoint = None
            if isinstance(row.checkpoint, dict):
                run = self.store._run(db, row.run_id)
                if run is not None and run.methodology_version == METHODOLOGY:
                    checkpoint = CriticalCheckpoint.model_validate(
                        row.checkpoint, strict=False
                    ).for_claim(lease)
            updates: dict[str, object] = (
                {"checkpoint": checkpoint.payload()} if checkpoint is not None else {}
            )
            updates.update(self._close_waiting(row))
            self._update(db, row.run_id, status="running", lease=lease, reason=None, **updates)
            claimed = self._work(db, self._row(db, row.run_id))
            if checkpoint is not None and checkpoint.in_flight:
                claimed._search_reserved = True
            return claimed

    def settle_interruption(self, job: Work, lease: UUID) -> None:
        run_id = job.run.id
        with write_transaction(self.engine) as db:
            row = (
                db.execute(self.jobs.select().where(self.jobs.c.run_id == run_id))
                .mappings()
                .one_or_none()
            )
            if row is None:
                return
            updates: dict[str, object] = {}
            if isinstance(row.checkpoint, dict) and row.checkpoint.get("reservation_id") == str(
                lease
            ):
                checkpoint = CriticalCheckpoint.model_validate(row.checkpoint, strict=False)
                updates["checkpoint"] = checkpoint.settle(job.active_search_ms or 0).payload()
            if (
                "performance" in self.jobs.c
                and row.lease in (None, lease)
                and row.committed_steps == job.committed_steps
            ):
                performance = self._performance(row)
                self._phase_timing(job, performance).interrupt(job.timing)
                updates["performance"] = performance.model_dump(mode="json")
            if updates:
                self._update(db, run_id, **updates)

    def owns(self, run_id: UUID, lease: UUID) -> bool:
        with self.engine.connect() as db:
            return self._owned(db, run_id, lease) is not None

    def _owned(self, db: sa.Connection, run_id: UUID, lease: UUID) -> sa.RowMapping | None:
        return (
            db.execute(
                self.jobs.select().where(
                    self.jobs.c.run_id == run_id,
                    self.jobs.c.lease == lease,
                )
            )
            .mappings()
            .one_or_none()
        )

    @staticmethod
    def _phase_timing(job: Work, performance: Performance) -> PhaseTiming:
        if (
            job.run.methodology_version == METHODOLOGY
            and job.standard_total is not None
            and job.committed_steps >= job.standard_total
        ):
            return performance.critical
        return performance.standard

    def publish(self, run_id: UUID, lease: UUID, step: Step, timing: Timing | None = None) -> bool:
        start = monotonic_ns()
        with write_transaction(self.engine) as db:
            row = self._owned(db, run_id, lease)
            if row is None:
                return False
            if step.evidence.lifecycle is not None:
                raise AnalysisError("The queue owns the run lifecycle.")
            job = self._work(db, row)
            started = job.run.started_at_ms or max(now_ms(), job.run.created_at_ms)
            lifecycle = Lifecycle(started_at_ms=started)
            if step.completed:
                lifecycle = Lifecycle(
                    status="completed",
                    started_at_ms=started,
                    completed_at_ms=max(now_ms(), started),
                )
            self.store.apply_in(
                db, run_id, step.evidence.model_copy(update={"lifecycle": lifecycle})
            )
            updates: dict[str, object] = {}
            if timing is not None and "performance" in self.jobs.c:
                timing.database_ms += (monotonic_ns() - start) / 1e6
                performance = self._performance(row)
                positions = step.evidence.positions
                self._phase_timing(job, performance).add(
                    timing,
                    hits=sum(position.reuse_origin is not None for position in positions),
                    lookups=sum(position.reuse_lookup_us is not None for position in positions),
                )
                updates["performance"] = performance.model_dump(mode="json")
                if row.performance_key is None:
                    updates["performance_key"] = performance_key(job.run, job.fresh)
            self._update(
                db,
                run_id,
                status="completed" if step.completed else "queued",
                lease=None,
                committed_steps=row.committed_steps + 1,
                checkpoint=step.checkpoint,
                **updates,
            )
            return True

    def stop_claim(self, run_id: UUID, lease: UUID, reason: str, *, pause: bool) -> None:
        with write_transaction(self.engine) as db:
            row = self._owned(db, run_id, lease)
            if row is None:
                return
            if pause:
                self._update(db, run_id, status="paused", reason=reason, lease=None)
            else:
                self._finish(db, self._work(db, row), "failed", reason)

    def validate_snapshot(self) -> None:
        with self.engine.connect() as db:
            if db.execute(sa.select(self.controls.c.paused)).scalar_one_or_none() is None:
                raise AnalysisError("Stored queue controls are missing.")
            for row in db.execute(self.jobs.select()).mappings():
                job = self._view(db, row, {row.run_id: Estimate()})
                if "performance" in row:
                    if row.standard_total != job.progress.standard.total or (
                        row.performance_key is not None
                        and row.performance_key != performance_key(job.run, job.fresh)
                    ):
                        raise AnalysisError("Stored performance settings do not match the job.")
                    if (
                        job.performance.standard.steps + job.performance.critical.steps
                        > job.committed_steps
                    ):
                        raise AnalysisError("Stored performance exceeds committed work.")
                expected = "incomplete" if job.status in ACTIVE else job.status
                spec = RunSpec.model_validate(job.run.model_dump(include=set(RunSpec.model_fields)))
                digest = canonical_digest(
                    spec.model_dump(mode="json", exclude={"id", "created_at_ms"})
                )
                if job.run.status != expected or row.equivalence != digest:
                    raise AnalysisError("Stored job does not match its analysis run.")
                p = self.store.positions.c
                if job.fresh and db.scalar(
                    sa.select(
                        sa.exists().where(p.run_id == job.run.id, p.reuse_lookup_us.is_not(None))
                    )
                ):
                    raise AnalysisError("A fresh job contains evidence reuse lookups.")
                if job.run.methodology_version != METHODOLOGY:
                    continue
                if isinstance(job.checkpoint, dict):
                    self._validate_critical_checkpoint(db, self._work(db, row))
                elif (
                    job.status == "completed"
                    or job.committed_steps > job.run.coverage.moves_total + 1
                    or db.scalar(
                        sa.select(sa.exists().where(self.store.critical.c.run_id == job.run.id))
                    )
                ):
                    raise AnalysisError("The stored critical phase has no checkpoint.")

    def _validate_critical_checkpoint(self, db: sa.Connection, job: Work) -> None:
        checkpoint = CriticalCheckpoint.model_validate(job.checkpoint, strict=False)
        evidence = self.store._read_run(db, job.run)
        plies = evidence.run.coverage.moves_total
        positions = {item.id: item for item in evidence.positions}
        last_standard = positions.get(checkpoint.standard_position)
        pending = {
            item.id: item for item in evidence.critical if item.verification_status == "pending"
        }
        revisions = {item.supersedes_id for item in evidence.critical if item.supersedes_id}
        searches = {
            item.id: item for item in positions.values() if item.purpose.startswith("critical_")
        }
        charged_ids = set()
        for charge in checkpoint.charges:
            if charge.ply not in checkpoint.candidates:
                raise AnalysisError("A critical charge refers to a different candidate.")
            if charge.position_id is None:
                if charge.estimated and charge.active_ms != SEARCH_MS:
                    raise AnalysisError("An unmeasured interruption must retain its reservation.")
                continue
            item = searches.get(charge.position_id)
            if (
                item is None
                or item.id in charged_ids
                or item.purpose != f"critical_{charge.kind}"
                or item.position_index != charge.ply - 1
                or item.duration_ms != charge.active_ms
                or charge.estimated
            ):
                raise AnalysisError("A critical charge disagrees with its search evidence.")
            charged_ids.add(item.id)
        consumed = (len(searches) - len(charged_ids)) * SEARCH_MS + sum(
            charge.active_ms for charge in checkpoint.charges
        )
        alternative_checks = {
            (item.position_index + 1, item.purpose)
            for item in searches.values()
            if item.purpose in {"critical_alternatives", "critical_deeper_alternatives"}
        }
        alternative_checks.update(
            (charge.ply, f"critical_{charge.kind}")
            for charge in checkpoint.charges
            if charge.kind in {"alternatives", "deeper_alternatives"}
        )
        if (checkpoint.in_flight or checkpoint.retry) and checkpoint.search in {
            "alternatives",
            "deeper_alternatives",
        }:
            alternative_checks.add(
                (checkpoint.candidates[checkpoint.cursor], f"critical_{checkpoint.search}")
            )
        alternatives = sum(purpose == "critical_alternatives" for _, purpose in alternative_checks)
        deeper_alternatives = sum(
            purpose == "critical_deeper_alternatives" for _, purpose in alternative_checks
        )
        resolved = (
            checkpoint.preliminary_ids
            if job.status in ("failed", "cancelled")
            else checkpoint.preliminary_ids[: checkpoint.cursor]
        )
        if (
            last_standard is None
            or last_standard.purpose != "standard"
            or last_standard.position_index != plies
            or set(checkpoint.preliminary_ids) != set(pending)
            or set(resolved) != revisions
            or checkpoint.reserved_ms != consumed + checkpoint.in_flight * SEARCH_MS
            or checkpoint.multipv3 != alternatives
            or checkpoint.multipv5 != deeper_alternatives
            or (job.status == "completed" and checkpoint.cursor != len(checkpoint.candidates))
        ):
            raise AnalysisError("Stored critical checkpoint disagrees with analysis evidence.")
        blocks = (plies + 79) // 80
        if alternatives > 4 * blocks or deeper_alternatives > 2 * blocks:
            raise AnalysisError("Stored critical checkpoint exceeds its MultiPV budget.")
        blocks_used: dict[int, list[str]] = {}
        for ply, identity in zip(checkpoint.candidates, checkpoint.preliminary_ids, strict=True):
            candidate = pending[identity]
            if candidate.move_ply != ply or not 1 <= ply <= plies:
                raise AnalysisError("Stored critical checkpoint refers to a different source ply.")
            blocks_used.setdefault((ply - 1) // 80, []).append(candidate.provenance)
        if any(
            len(flags) > 12 or sum(value.startswith("unstable") for value in flags) > 4
            for flags in blocks_used.values()
        ):
            raise AnalysisError("Stored critical checkpoint exceeds its candidate budget.")
        for kind, identity in checkpoint.evidence.items():
            item = positions.get(identity)
            if (
                item is None
                or item.purpose != f"critical_{kind}"
                or item.position_index != checkpoint.candidates[checkpoint.cursor] - 1
                or item.configuration != job.run.configuration
            ):
                raise AnalysisError(
                    "Stored critical checkpoint refers to different search evidence."
                )
