"""Explainable priority proposals and an explicitly approved local priority set."""

import json
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, Engine

from backend.database.connection import write_transaction
from backend.modules.performance.corpus import PerformanceFilters, read_snapshot
from backend.modules.weakness.diagnostic_review import cohort_sources, hypothesis, revision_evidence
from backend.modules.weakness.hypotheses import (
    HypothesisStore,
    NonBlank,
    Record,
    Review,
    canonical,
    source_status,
    validation_current,
)
from backend.modules.weakness.refresh import input_signature, ledger

Priority = Literal["high", "medium", "low"]


class PriorityRequest(Record):
    action: Literal["activate", "modify", "retire"]
    level: Priority | None = None
    rationale: NonBlank
    training_action: NonBlank | None = None


class PriorityConflict(ValueError):
    """The proposal's approval base changed or conflicts with an approved decision."""


def generation(db: Connection) -> int:
    return int(
        db.exec_driver_sql(
            "SELECT coalesce(max(approval_number), 0) FROM training_priority_proposal"
        ).scalar_one()
    )


def current_slot(db: Connection, identity: int) -> Any:
    return (
        db.exec_driver_sql(
            """SELECT slot, level, approval_number FROM active_training_priority
           WHERE hypothesis_id=?""",
            (identity,),
        )
        .mappings()
        .one_or_none()
    )


def validation_records(db: Connection, identity: int, number: int) -> list[dict[str, Any]]:
    return [
        {
            "id": row.id,
            "outcome": row.outcome,
            "sources_current": validation_current(db, json.loads(row.definition)),
        }
        for row in db.exec_driver_sql(
            """SELECT id, definition, coalesce(json_extract(assessment, '$.outcome'), 'pending')
                   AS outcome FROM diagnostic_validation
               WHERE hypothesis_id=? AND number=? ORDER BY id""",
            (identity, number),
        )
    ]


def shared_evidence(
    db: Connection, identity: int, evidence: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    support = {(row["game_id"], row["ply"]) for row in evidence if row["role"] == "support"}
    if not support:
        return []
    shared = []
    for row in db.exec_driver_sql(
        """SELECT rel.hypothesis_id, rel.game_id, rel.ply, rel.evidence_id
           FROM hypothesis_revision_evidence rel
           JOIN hypothesis_revision rev USING (hypothesis_id, number)
           WHERE rel.role='support' AND rel.hypothesis_id<>?
             AND NOT json_extract(rev.content, '$.archived')
             AND rel.number=(SELECT max(number) FROM hypothesis_revision
                             WHERE hypothesis_id=rel.hypothesis_id)
           ORDER BY rel.hypothesis_id, rel.game_id, rel.ply""",
        (identity,),
    ).mappings():
        if any(
            row["game_id"] == game and (row["ply"] == ply or not row["ply"] or not ply)
            for game, ply in support
        ):
            shared.append(dict(row))
    return shared


def observation_context(
    db: Connection, identity: int, refresh_id: int | None
) -> dict[str, Any] | None:
    if refresh_id is None:
        return None
    row = db.exec_driver_sql(
        """SELECT scope, signature, content FROM weakness_refresh WHERE id=? AND id=(
               SELECT max(id) FROM weakness_refresh w WHERE w.scope=weakness_refresh.scope
           )""",
        (refresh_id,),
    ).first()
    if row is None:
        raise PriorityConflict("The observation snapshot is unknown or superseded.")
    path = db.engine.url.database
    assert path is not None
    with read_snapshot(Path(path)) as source:
        if (
            input_signature(source, PerformanceFilters.model_validate_json(row.scope))
            != row.signature
        ):
            raise PriorityConflict("The observation inputs changed. Refresh the scope first.")
    saved = json.loads(row.content)
    key = db.exec_driver_sql(
        """SELECT category, scope_key, explanation_key FROM training_hypothesis WHERE id=?""",
        (identity,),
    ).one()
    candidate = next(
        (item for item in saved["candidates"].values() if item["identity"] == list(key)), None
    )
    if candidate is None:
        raise ValueError("The observation snapshot does not match the hypothesis identity.")
    return {
        "refresh_id": refresh_id,
        "metric": candidate["metric"],
        "trend": candidate["trend"],
        "training_action": candidate["training_action"],
        "limitations": candidate["limitations"],
        "sources_current": validation_current(
            db,
            {
                "samples": [
                    {"game_id": game, "game_revision": version}
                    for part in ("sources", "prior_sources")
                    for game, version in saved[part].items()
                ]
            },
        ),
    }


def proposal_stale(db: Connection, record: Any, content: dict[str, Any]) -> bool:
    identity, number = record.hypothesis_id, record.number
    _, _, latest = hypothesis(db, (identity, number))
    if (
        record.refresh_id is not None
        and db.exec_driver_sql(
            """SELECT 1 FROM weakness_refresh w WHERE w.id=? AND w.id=(
               SELECT max(id) FROM weakness_refresh WHERE scope=w.scope
           )""",
            (record.refresh_id,),
        ).first()
        is None
    ):
        return True
    return (
        not latest
        or ledger(db) != content["analytics_revision"]
        or generation(db) != content["approval_generation"]
        or validation_records(db, identity, number) != content["validations"]
        or shared_evidence(db, identity, revision_evidence(db, (identity, number)))
        != content["shared_support"]
    )


class PriorityStore:
    """Use the shared engine and restore admission gate in live callers."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def propose(
        self,
        proposal_id: UUID,
        revision: tuple[int, int],
        request: PriorityRequest,
        *,
        refresh_id: int | None = None,
    ) -> None:
        identity, number = revision
        payload = request.model_dump(mode="json")
        if (request.action == "retire") != (request.level is None):
            raise ValueError("Activation and modification require a level. Retirement clears it.")
        with write_transaction(self.engine) as db:
            existing = db.exec_driver_sql(
                """SELECT hypothesis_id, number, refresh_id, content FROM training_priority_proposal
                   WHERE id=?""",
                (str(proposal_id),),
            ).first()
            if existing is not None:
                if (existing.hypothesis_id, existing.number, existing.refresh_id) == (
                    identity,
                    number,
                    refresh_id,
                ) and json.loads(existing.content)["request"] == payload:
                    return
                raise PriorityConflict("The proposal ID already belongs to a different request.")
            _, proposal, latest = hypothesis(db, revision)
            active = current_slot(db, identity)
            if not latest or (proposal.archived and request.action != "retire"):
                raise PriorityConflict("The requested hypothesis revision is no longer actionable.")
            if (request.action == "activate") != (active is None):
                raise PriorityConflict("The requested action conflicts with the active priority.")
            evidence = revision_evidence(db, revision)
            sources = [
                {
                    "evidence_id": row["id"],
                    "game_id": row["game_id"],
                    "ply": row["ply"],
                    "game_revision": row["game_revision"],
                    "role": row["role"],
                    "status": source_status(db, row["game_id"], row["game_revision"]),
                }
                for row in evidence
            ]
            observation = observation_context(db, identity, refresh_id)
            overlap = shared_evidence(db, identity, evidence)
            limitations = ["Priority levels require user judgment. No ranking is computed."]
            if observation is None or observation["metric"]["rate"] is None:
                limitations.append("Comparable frequency is unavailable for this proposal.")
            if observation is None or observation["metric"]["severity"] is None:
                limitations.append("Comparable severity is unavailable for this proposal.")
            if observation is not None and not observation["sources_current"]:
                limitations.append("The observation snapshot contains stale sources.")
            if overlap:
                limitations.append("Shared support receives no independent corroboration credit.")
            if not any(row["role"] == "support" and row["status"] == "current" for row in sources):
                limitations.append("Current supporting evidence is unavailable.")
            if request.training_action is None and observation is None:
                limitations.append("A trainable action requires manual review.")
            content = {
                "request": payload,
                "previous": dict(active) if active is not None else None,
                "approval_generation": generation(db),
                "analytics_revision": ledger(db),
                "diagnostic_confidence": proposal.confidence,
                "confirmation_current": (
                    HypothesisStore._confirmation_current(db, identity, number, proposal)
                    and validation_current(
                        db,
                        {
                            "samples": evidence,
                            "cohort_sources": cohort_sources(evidence),
                        },
                    )
                ),
                "validations": validation_records(db, identity, number),
                "evidence": sources,
                "aggregate_sources_current": validation_current(
                    db, {"samples": cohort_sources(evidence)}
                ),
                "observation": observation,
                "shared_support": overlap,
                "limitations": limitations,
            }
            db.exec_driver_sql(
                """INSERT INTO training_priority_proposal
                   (id, hypothesis_id, number, content, refresh_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (str(proposal_id), identity, number, canonical(content), refresh_id),
            )

    def decide(self, proposal_id: UUID, review: Review) -> str:
        if review.decision == "uncertain":
            raise ValueError("Use agreement to approve or disagreement to reject a proposal.")
        if review.positions:
            raise ValueError("Priority decisions bind the reviewed proposal and its evidence.")
        decision = "approved" if review.decision == "agree" else "rejected"
        payload = canonical(review.model_dump(mode="json"))
        with write_transaction(self.engine) as db:
            # Reserve the write transaction before reading the approval generation.
            db.exec_driver_sql("UPDATE training_priority_proposal SET decision=NULL WHERE 0")
            record = db.exec_driver_sql(
                "SELECT * FROM training_priority_proposal WHERE id=?", (str(proposal_id),)
            ).first()
            if record is None:
                raise ValueError("Unknown priority proposal.")
            if record.decision is not None:
                if record.review == payload:
                    return str(record.decision)
                raise PriorityConflict("The priority proposal has already been reviewed.")
            number = None
            if decision == "approved":
                content = json.loads(record.content)
                if proposal_stale(db, record, content):
                    raise PriorityConflict("The priority proposal is stale. Review a new proposal.")
                number = content["approval_generation"] + 1
            db.exec_driver_sql(
                """UPDATE training_priority_proposal
                   SET decision=?, review=?, approval_number=?, reviewed_at=CURRENT_TIMESTAMP
                   WHERE id=?""",
                (decision, payload, number, str(proposal_id)),
            )
            if number is not None:
                self._apply(db, record.hypothesis_id, number, content)
            return decision

    @staticmethod
    def _apply(db: Connection, identity: int, number: int, content: dict[str, Any]) -> None:
        request = content["request"]
        if request["action"] == "retire":
            db.exec_driver_sql(
                "DELETE FROM active_training_priority WHERE hypothesis_id=?", (identity,)
            )
        elif request["action"] == "modify":
            db.exec_driver_sql(
                """UPDATE active_training_priority SET level=?, approval_number=?
                   WHERE hypothesis_id=?""",
                (request["level"], number, identity),
            )
        else:
            occupied = set(
                db.exec_driver_sql("SELECT slot FROM active_training_priority").scalars()
            )
            slot = next((slot for slot in (1, 2, 3) if slot not in occupied), None)
            if slot is None:
                raise PriorityConflict("Three priorities are already active.")
            db.exec_driver_sql(
                "INSERT INTO active_training_priority VALUES (?, ?, ?, ?)",
                (slot, identity, number, request["level"]),
            )

    def active(self) -> list[dict[str, Any]]:
        with self.engine.connect() as db:
            return [
                dict(row)
                for row in db.exec_driver_sql(
                    """SELECT a.slot, a.hypothesis_id, a.level, p.id AS proposal_id
                       FROM active_training_priority a JOIN training_priority_proposal p
                         USING (approval_number) ORDER BY a.slot"""
                ).mappings()
            ]

    def history(self, identity: int) -> list[dict[str, Any]]:
        with self.engine.connect() as db:
            result = []
            for row in db.exec_driver_sql(
                """SELECT * FROM training_priority_proposal WHERE hypothesis_id=?
                   ORDER BY rowid""",
                (identity,),
            ):
                content = json.loads(row.content)
                result.append(
                    {
                        **dict(row._mapping),
                        "content": content,
                        "review": json.loads(row.review) if row.review is not None else None,
                        "status": row.decision
                        or ("stale" if proposal_stale(db, row, content) else "pending"),
                    }
                )
            return result
