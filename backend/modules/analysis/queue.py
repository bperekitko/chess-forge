"""Persistent scheduling and atomic publication of analysis steps."""

from time import time_ns
from typing import Annotated, Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from pydantic import Field, JsonValue

from backend.database.connection import write_transaction
from backend.modules.analysis.models import (
    AnalysisRun,
    EvidenceBatch,
    Lifecycle,
    RunRequest,
    RunSpec,
    RunSummary,
    canonical_digest,
)
from backend.modules.analysis.store import AnalysisError, AnalysisStore
from backend.modules.games.models import GameRecord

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
    sequence: int
    run: AnalysisRun
    status: Status
    priority: Priority
    committed_steps: int
    checkpoint: JsonValue
    reason: str | None
    updated_at_ms: int


class Job(Work):
    run: RunSummary


class QueueStatus(GameRecord):
    paused: bool
    counts: dict[Status, int]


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
        return QueueStatus(paused=self._paused(db), counts=counts)

    def status(self) -> QueueStatus:
        with self.engine.connect() as db:
            return self._status(db)

    def set_paused(self, paused: bool) -> QueueStatus:
        with write_transaction(self.engine) as db:
            db.execute(self.controls.update().values(paused=paused))
            if paused:
                self._requeue_running(db, "queue_paused")
            return self._status(db)

    def _view(self, db: sa.Connection, row: sa.RowMapping) -> Job:
        work = self._work(db, row)
        return Job.model_validate(work.model_dump() | {"run": self.store._summary(db, work.run)})

    def _work(self, db: sa.Connection, row: sa.RowMapping) -> Work:
        run = self.store._run(db, row.run_id)
        if run is None:
            raise AnalysisError("The job run is missing.")
        return Work.model_validate(
            {
                **{key: row[key] for key in Work.model_fields if key != "run"},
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

    def get(self, run_id: UUID) -> Job:
        with self.engine.connect() as db:
            return self._view(db, self._row(db, run_id))

    def resume_candidate(self, run_id: UUID) -> tuple[Job, UUID | None]:
        with self.engine.connect() as db:
            row = self._row(db, run_id)
            return self._view(db, row), row.mutation_id

    def list_jobs(self, after: int, limit: int) -> list[Job]:
        with self.engine.connect() as db:
            rows = db.execute(
                self.jobs.select()
                .where(self.jobs.c.sequence > after)
                .order_by(self.jobs.c.sequence)
                .limit(limit)
            ).mappings()
            return [self._view(db, row) for row in rows]

    def _enqueue(
        self,
        db: sa.Connection,
        spec: RunSpec,
        priority: int,
        *,
        repeat: bool,
        expected_source: str | None = None,
    ) -> Job:
        digest = canonical_digest(spec.model_dump(mode="json", exclude={"id", "created_at_ms"}))
        jobs = self.jobs.c
        equivalent = (jobs.game_id == spec.game_id, jobs.equivalence == digest)
        if db.scalar(sa.select(sa.exists().where(*equivalent, jobs.status.in_(ACTIVE)))):
            raise AnalysisError("An equivalent active job already exists.")
        if not repeat and db.scalar(sa.select(sa.exists().where(*equivalent))):
            raise AnalysisError("Use retry or explicit reanalysis for an existing request.")
        run = self.store.create_in(db, spec, expected_source=expected_source)
        db.execute(
            self.jobs.insert().values(
                run_id=run.id,
                game_id=run.game_id,
                equivalence=digest,
                status="queued",
                priority=priority,
                committed_steps=0,
                updated_at_ms=now_ms(),
            )
        )
        return self._view(db, self._row(db, run.id))

    def enqueue_standard(self, request: RequestSpec, expected_source: str) -> Job:
        with write_transaction(self.engine) as db:
            return self._enqueue(
                db,
                self._run_spec(request),
                request.priority,
                repeat=False,
                expected_source=expected_source,
            )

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

    def _update(self, db: sa.Connection, run_id: UUID, **values: object) -> None:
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
                self._update(db, run_id, status="paused", reason="user", lease=None)
            elif (
                action == "resume"
                and row.status == "paused"
                and approved == (view, row.mutation_id)
            ):
                self._update(db, run_id, status="queued", reason=None, lease=None)
            elif action == "cancel" and row.status in ACTIVE:
                self._finish(db, view, "cancelled", "Cancelled by user.")
            elif (action == "retry" and row.status == "failed") or (
                action == "reanalyze" and row.status in FINAL
            ):
                spec = RunSpec.model_validate(
                    view.run.model_dump(include=set(RunSpec.model_fields))
                    | {"id": uuid4(), "created_at_ms": now_ms()}
                )
                return self._enqueue(db, spec, row.priority, repeat=True)
            else:
                raise AnalysisError("This operation is unavailable in the current job state.")
            return self._view(db, self._row(db, run_id))

    def _finish(
        self,
        db: sa.Connection,
        job: Work,
        status: Literal["failed", "cancelled"],
        reason: str,
    ) -> None:
        self.store.apply_in(
            db,
            job.run.id,
            EvidenceBatch(
                lifecycle=Lifecycle(
                    status=status,
                    completed_at_ms=max(now_ms(), job.run.started_at_ms or job.run.created_at_ms),
                    failure=reason if status == "failed" else None,
                    incomplete_reason=reason,
                )
            ),
        )
        self._update(db, job.run.id, status=status, reason=reason, lease=None)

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
            self._update(db, row.run_id, status="running", lease=lease, reason=None)
            return self._work(db, self._row(db, row.run_id))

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

    def publish(self, run_id: UUID, lease: UUID, step: Step) -> None:
        with write_transaction(self.engine) as db:
            row = self._owned(db, run_id, lease)
            if row is None:
                return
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
            self._update(
                db,
                run_id,
                status="completed" if step.completed else "queued",
                lease=None,
                committed_steps=row.committed_steps + 1,
                checkpoint=step.checkpoint,
            )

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
                job = self._view(db, row)
                expected = "incomplete" if job.status in ACTIVE else job.status
                spec = RunSpec.model_validate(job.run.model_dump(include=set(RunSpec.model_fields)))
                digest = canonical_digest(
                    spec.model_dump(mode="json", exclude={"id", "created_at_ms"})
                )
                if job.run.status != expected or row.equivalence != digest:
                    raise AnalysisError("Stored job does not match its analysis run.")
