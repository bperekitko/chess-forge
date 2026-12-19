"""Transactional persistence for explicitly authored training hypotheses."""

import json
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Connection, Engine

from backend.database.connection import write_transaction
from backend.modules.weakness.evidence_positions import game_positions

NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Confidence = Literal["confirmed", "probable", "suspected", "insufficient_evidence"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Evidence(Record):
    game_id: NonBlank
    ply: int = Field(ge=0)
    game_revision: int = Field(ge=0)
    snapshot: dict[str, Any]
    role: Literal["support", "counter"]


def observation_reference(
    report: dict[str, Any],
    window: str,
    game_id: str,
    ply: int,
    role: Literal["support", "counter"],
) -> Evidence:
    """Capture a game or decision from the observation engine's committed snapshot."""
    selected = report["windows"][window]
    game = selected["evidence"][game_id]
    finding = (
        game["moves"][ply]
        if ply
        else {
            metric: [row for row in rows if row["game"] == game_id]
            for metric, rows in selected["observations"].items()
        }
    )
    return Evidence(
        game_id=game_id,
        ply=ply,
        game_revision=game["analytics_revision"],
        role=role,
        snapshot={
            "contract": {key: value for key, value in report.items() if key != "windows"},
            "window": window,
            "metrics": selected["metrics"],
            "coverage": selected["coverage"],
            "cohort_revisions": {
                identity: item["analytics_revision"]
                for identity, item in selected["evidence"].items()
            },
            "provenance": {key: value for key, value in game.items() if key != "moves"},
            "finding": finding,
        },
    )


class Review(Record):
    id: UUID
    reviewer: NonBlank
    decision: Literal["agree", "disagree", "uncertain"]
    rationale: NonBlank
    positions: tuple[tuple[str, int], ...] = ()


class Proposal(Record):
    statement: NonBlank
    methodology: NonBlank
    rationale: NonBlank
    confidence: Confidence
    validation_id: UUID | None = None
    priority: Literal["high", "medium", "low"] | None = None
    effectiveness: NonBlank | None = None
    archived: bool = False
    review: Review | None = None


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def links(db: Connection, identity: int, number: int) -> list[tuple[str, int, int, str]]:
    return [
        (row.game_id, row.ply, row.evidence_id, row.role)
        for row in db.exec_driver_sql(
            """SELECT game_id, ply, evidence_id, role FROM hypothesis_revision_evidence
               WHERE hypothesis_id=? AND number=? ORDER BY game_id, ply""",
            (identity, number),
        )
    ]


def alternatives(db: Connection, identity: int, number: int) -> list[int]:
    return [
        int(row[0])
        for row in db.exec_driver_sql(
            """SELECT alternative_id FROM hypothesis_alternative
               WHERE hypothesis_id=? AND number=? ORDER BY alternative_id""",
            (identity, number),
        )
    ]


def source_status(db: Connection, game_id: str, revision: int) -> str:
    live = db.exec_driver_sql(
        """SELECT coalesce(ar.revision, 0), game.included_in_diagnostics FROM game
           LEFT JOIN analytics_revision ar ON ar.game_id=game.id WHERE game.id=?""",
        (game_id,),
    ).first()
    if live is None:
        return "unavailable"
    if live[0] != revision or not live[1]:
        return "stale"
    return "current"


def validation_current(db: Connection, definition: dict[str, Any]) -> bool:
    refs = {
        (item["game_id"], item["game_revision"])
        for item in definition["samples"]
        + definition.get("competing_sources", [])
        + definition.get("cohort_sources", [])
        if item["game_id"] is not None
    }
    return all(source_status(db, game, version) == "current" for game, version in refs)


def supporting_validation(
    db: Connection, identity: int, validation_id: UUID | None
) -> tuple[int, Review] | None:
    if validation_id is None:
        return None
    record = db.exec_driver_sql(
        """SELECT number, definition, assessment FROM diagnostic_validation
           WHERE id=? AND hypothesis_id=? AND assessment IS NOT NULL""",
        (str(validation_id), identity),
    ).first()
    if record is None:
        return None
    assessment = json.loads(record.assessment)
    if assessment["outcome"] != "supported" or not validation_current(
        db, json.loads(record.definition)
    ):
        return None
    return int(record.number), Review.model_validate(assessment["review"]["user"])


class HypothesisStore:
    """Use the shared engine and the existing restore admission gate in live callers."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def save(
        self,
        identity: tuple[str, str, str],
        proposal: Proposal,
        *,
        expected_revision: int = 0,
        evidence: tuple[Evidence, ...] = (),
        competing: tuple[int, ...] = (),
        require_current: tuple[tuple[str, int], ...] = (),
        expected_analytics_revision: int | None = None,
    ) -> tuple[int, int]:
        keys = tuple(" ".join(key.casefold().split()) for key in identity)
        if not all(keys):
            raise ValueError("Hypothesis identity keys must be nonempty.")
        by_slot: dict[tuple[str, int], tuple[int, str, str]] = {}
        for item in evidence:
            slot = (item.game_id, item.ply)
            value = (item.game_revision, canonical(item.snapshot), item.role)
            if slot in by_slot and by_slot[slot] != value:
                raise ValueError("Conflicting evidence for the same game or decision.")
            by_slot[slot] = value
        review = proposal.review
        if review and not set(review.positions) <= by_slot.keys():
            raise ValueError("Reviewed positions must reference evidence in this revision.")
        content = canonical(proposal.model_dump(mode="json"))
        competing_ids = sorted(set(competing))
        with write_transaction(self.engine) as db:
            if expected_analytics_revision is not None and expected_analytics_revision != (
                db.exec_driver_sql(
                    "SELECT revision FROM analytics_revision WHERE game_id=''"
                ).scalar_one()
            ):
                raise ValueError("Observation sources changed before saving. Refresh evidence.")
            if any(
                source_status(db, game, version) != "current" for game, version in require_current
            ):
                raise ValueError("Selected evidence changed before saving.")
            db.exec_driver_sql(
                """INSERT INTO training_hypothesis(category, scope_key, explanation_key)
                   VALUES (?, ?, ?) ON CONFLICT DO NOTHING""",
                keys,
            )
            hypothesis_id = int(
                db.exec_driver_sql(
                    """SELECT id FROM training_hypothesis
                   WHERE category=? AND scope_key=? AND explanation_key=?""",
                    keys,
                ).scalar_one()
            )
            previous = db.exec_driver_sql(
                """SELECT number, content FROM hypothesis_revision WHERE hypothesis_id=?
                   ORDER BY number DESC LIMIT 1""",
                (hypothesis_id,),
            ).first()
            current = previous.number if previous else 0
            linked = []
            for (game_id, ply), (version, snapshot, role) in sorted(by_slot.items()):
                reference = (game_id, ply, version, snapshot)
                db.exec_driver_sql(
                    """INSERT INTO hypothesis_evidence(game_id, ply, game_revision, snapshot)
                       VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING""",
                    reference,
                )
                record = db.exec_driver_sql(
                    """SELECT id, position_inventory FROM hypothesis_evidence WHERE game_id=?
                       AND ply=? AND game_revision=? AND snapshot=?""",
                    reference,
                ).one()
                if (
                    record.position_inventory is None
                    and source_status(db, game_id, version) == "current"
                ):
                    try:
                        inventory = sorted(game_positions(db, game_id, ply))
                    except ValueError:
                        inventory = None
                    if inventory is not None:
                        db.exec_driver_sql(
                            "UPDATE hypothesis_evidence SET position_inventory=? WHERE id=?",
                            (canonical(inventory), record.id),
                        )
                linked.append((game_id, ply, record.id, role))
            evidence_current = all(
                source_status(db, game_id, value[0]) == "current"
                for (game_id, _), value in by_slot.items()
            )
            if (
                previous is not None
                and Proposal.model_validate_json(previous.content) == proposal
                and links(db, hypothesis_id, current) == linked
                and alternatives(db, hypothesis_id, current) == competing_ids
            ):
                if proposal.confidence == "confirmed" and (
                    not evidence_current
                    or not self._confirmation_current(db, hypothesis_id, current, proposal)
                ):
                    raise ValueError("The stored confirmation is historical or stale.")
                return hypothesis_id, current
            if current != expected_revision:
                raise ValueError("The hypothesis revision has changed.")
            if proposal.confidence == "confirmed":
                validated = supporting_validation(db, hypothesis_id, proposal.validation_id)
                if (
                    validated != (current, review)
                    or previous is None
                    or proposal.archived
                    or not evidence_current
                ):
                    raise ValueError("Confirmation requires supported independent validation.")
                basis = Proposal.model_validate_json(previous.content)
                if (
                    basis.archived
                    or (proposal.statement, proposal.methodology, proposal.rationale)
                    != (basis.statement, basis.methodology, basis.rationale)
                    or links(db, hypothesis_id, current) != linked
                    or alternatives(db, hypothesis_id, current) != competing_ids
                ):
                    raise ValueError("Confirmation must preserve the validated diagnostic basis.")
            elif proposal.validation_id is not None:
                raise ValueError("A validation reference is reserved for confirmation.")
            if (
                review
                and db.exec_driver_sql(
                    """SELECT 1 FROM hypothesis_revision WHERE hypothesis_id=?
                   AND json_extract(content, '$.review.id')=? LIMIT 1""",
                    (hypothesis_id, str(review.id)),
                ).first()
            ):
                raise ValueError("A review already belongs to an earlier revision.")
            number = current + 1
            db.exec_driver_sql(
                "INSERT INTO hypothesis_revision(hypothesis_id, number, content) VALUES (?, ?, ?)",
                (hypothesis_id, number, content),
            )
            for link in linked:
                db.exec_driver_sql(
                    "INSERT INTO hypothesis_revision_evidence VALUES (?, ?, ?, ?, ?, ?)",
                    (hypothesis_id, number, *link),
                )
            for alternative_id in competing_ids:
                db.exec_driver_sql(
                    "INSERT INTO hypothesis_alternative VALUES (?, ?, ?)",
                    (hypothesis_id, number, alternative_id),
                )
            return hypothesis_id, number

    @staticmethod
    def _confirmation_current(
        db: Connection, identity: int, number: int, proposal: Proposal
    ) -> bool:
        return (
            proposal.confidence == "confirmed"
            and not proposal.archived
            and supporting_validation(db, identity, proposal.validation_id)
            == (number - 1, proposal.review)
        )

    def identities(self) -> dict[int, tuple[str, str, str]]:
        with self.engine.connect() as db:
            return {
                row.id: (row.category, row.scope_key, row.explanation_key)
                for row in db.exec_driver_sql(
                    """SELECT id, category, scope_key, explanation_key
                       FROM training_hypothesis ORDER BY id"""
                )
            }

    def history(self, identity: int) -> list[dict[str, Any]]:
        with self.engine.connect() as db:
            revisions = db.exec_driver_sql(
                """SELECT number, content, created_at FROM hypothesis_revision
                   WHERE hypothesis_id=? ORDER BY number""",
                (identity,),
            ).all()
            if not revisions:
                return []
            latest = {
                (game_id, ply): (evidence_id, role)
                for game_id, ply, evidence_id, role in links(db, identity, revisions[-1].number)
            }
            history = []
            for row in revisions:
                proposal = Proposal.model_validate_json(row.content)
                evidence = []
                for game_id, ply, evidence_id, role in links(db, identity, row.number):
                    record = db.exec_driver_sql(
                        "SELECT game_revision, snapshot FROM hypothesis_evidence WHERE id=?",
                        (evidence_id,),
                    ).one()
                    snapshot = json.loads(record.snapshot)
                    status = source_status(db, game_id, record.game_revision)
                    evidence.append(
                        {
                            "id": evidence_id,
                            "game_id": game_id,
                            "ply": ply,
                            "game_revision": record.game_revision,
                            "snapshot": snapshot,
                            "role": role,
                            "source_status": status,
                            "basis_current": status == "current"
                            and all(
                                source_status(db, source, version) == "current"
                                for source, version in snapshot.get("cohort_revisions", {}).items()
                            ),
                            "superseded": latest.get((game_id, ply)) != (evidence_id, role),
                        }
                    )
                history.append(
                    {
                        "number": row.number,
                        "created_at": row.created_at,
                        "proposal": proposal,
                        "alternatives": alternatives(db, identity, row.number),
                        "evidence": evidence,
                        "confirmation_current": (
                            row.number == revisions[-1].number
                            and self._confirmation_current(db, identity, row.number, proposal)
                            and all(item["basis_current"] for item in evidence)
                        ),
                    }
                )
            return history
