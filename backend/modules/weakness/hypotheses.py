"""Transactional persistence for explicitly authored training hypotheses."""

import json
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Connection, Engine

from backend.database.connection import write_transaction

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
                evidence_id = db.exec_driver_sql(
                    """SELECT id FROM hypothesis_evidence WHERE game_id=? AND ply=?
                       AND game_revision=? AND snapshot=?""",
                    reference,
                ).scalar_one()
                linked.append((game_id, ply, evidence_id, role))
            if (
                previous is not None
                and previous.content == content
                and links(db, hypothesis_id, current) == linked
                and alternatives(db, hypothesis_id, current) == competing_ids
            ):
                return hypothesis_id, current
            if current != expected_revision:
                raise ValueError("The hypothesis revision has changed.")
            if proposal.confidence == "confirmed" and (
                review is None
                or review.decision != "agree"
                or not any(value[2] == "support" for value in by_slot.values())
                or any(
                    source_status(db, game_id, value[0]) != "current"
                    for (game_id, _), value in by_slot.items()
                )
            ):
                raise ValueError("Confirmation requires a fresh agreement on current evidence.")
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
                    evidence.append(
                        {
                            "id": evidence_id,
                            "game_id": game_id,
                            "ply": ply,
                            "game_revision": record.game_revision,
                            "snapshot": json.loads(record.snapshot),
                            "role": role,
                            "source_status": source_status(db, game_id, record.game_revision),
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
                            and not proposal.archived
                            and proposal.confidence == "confirmed"
                            and all(item["source_status"] == "current" for item in evidence)
                        ),
                    }
                )
            return history
