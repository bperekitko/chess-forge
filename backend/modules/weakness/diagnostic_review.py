"""Persist prospective protocols and explicit, revision-bound reviews."""

import json
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Connection, Engine

from backend.database.connection import write_transaction
from backend.modules.weakness.evidence_positions import game_positions, position
from backend.modules.weakness.hypotheses import (
    HypothesisStore,
    NonBlank,
    Proposal,
    Record,
    Review,
    alternatives,
    canonical,
    source_status,
    validation_current,
)
from backend.modules.weakness.review_measurements import (
    Criterion,
    Measurement,
    Sample,
    assess,
    sample_issues,
)

Kind = Literal["diagnostic_validation", "training_intervention"]
Revision = tuple[int, int]


class Exposure(Record):
    rationale: NonBlank
    practice_fens: tuple[NonBlank, ...] = ()
    practice_games: tuple[UUID, ...] = ()


class Protocol(Record):
    criterion: Criterion
    selection: NonBlank
    limitations: NonBlank
    exposure: Exposure
    samples: tuple[Sample, ...]


class ValidationProtocol(Protocol):
    comparison: bool = False


class Intervention(Protocol):
    objective: NonBlank
    method: NonBlank
    resource: NonBlank
    dose: NonBlank
    review_conditions: NonBlank
    approval: Review
    transfer_criterion: Criterion


class QualitativeVerification(Record):
    method: Literal["recall", "replay", "annotated_review"]
    sample_ids: tuple[UUID, ...]
    finding: Literal["supports", "contradicts", "uncertain"]
    rationale: NonBlank


class ValidationReview(Record):
    user: Review
    measurements: tuple[Measurement, ...]
    exposure: Exposure
    counterevidence: dict[int, NonBlank]
    competing_explanations: dict[int, NonBlank]
    qualitative: QualitativeVerification | None = None


class InterventionReview(Record):
    user: Review
    measurements: tuple[Measurement, ...]
    exposure: Exposure
    follow_up: tuple[Sample, ...] = ()
    delivered_dose: NonBlank
    conditions_met: bool


def revision_evidence(db: Connection, revision: Revision) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.exec_driver_sql(
            """SELECT ev.id, ev.game_id, ev.ply, ev.game_revision, ev.snapshot,
                      ev.position_inventory, rel.role
               FROM hypothesis_revision_evidence rel
               JOIN hypothesis_evidence ev ON ev.id=rel.evidence_id
               WHERE rel.hypothesis_id=? AND rel.number=?
               ORDER BY ev.id""",
            revision,
        ).mappings()
    ]


def formation(db: Connection, revision: Revision, competing: list[Revision]) -> dict[str, Any]:
    history = db.exec_driver_sql(
        """SELECT number FROM hypothesis_revision
           WHERE hypothesis_id=? AND number<=? ORDER BY number""",
        revision,
    ).scalars()
    evidence = {
        row["id"]: row
        for anchor in [(revision[0], number) for number in history] + competing
        for row in revision_evidence(db, anchor)
    }
    positions: set[str] = set()
    unknown = []
    for row in evidence.values():
        try:
            if row["position_inventory"] is not None:
                positions.update(json.loads(row["position_inventory"]))
            elif source_status(db, row["game_id"], row["game_revision"]) == "current":
                positions.update(game_positions(db, row["game_id"], row["ply"]))
            else:
                finding = json.loads(row["snapshot"]).get("finding")
                if not row["ply"] or not isinstance(finding, dict) or not finding.get("position"):
                    raise ValueError("Historical position unavailable.")
                positions.add(position(finding["position"]))
        except ValueError:
            unknown.append(row["id"])
    games = sorted(
        {row["game_id"] for row in evidence.values()}
        | {item["game_id"] for item in cohort_sources(list(evidence.values()))}
    )
    return {
        "games": games,
        "fingerprints": fingerprints(db, games),
        "positions": sorted(positions),
        "unknown_evidence": sorted(unknown),
        "evidence_ids": sorted(evidence),
    }


def cohort_sources(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    versions = {
        (game, version)
        for row in evidence
        for game, version in json.loads(row["snapshot"]).get("cohort_revisions", {}).items()
    }
    return [{"game_id": game, "game_revision": version} for game, version in sorted(versions)]


def fingerprints(db: Connection, games: list[str]) -> list[str]:
    return sorted(
        {
            fingerprint
            for game in games
            if (
                fingerprint := db.exec_driver_sql(
                    "SELECT content_key FROM game WHERE id=?", (game,)
                ).scalar()
            )
            is not None
        }
    )


def freeze_exposure(db: Connection, exposure: Exposure) -> dict[str, list[str]]:
    games = sorted({game.hex for game in exposure.practice_games})
    positions = {position(fen) for fen in exposure.practice_fens}
    unknown = []
    for game in games:
        try:
            positions.update(game_positions(db, game, 0))
        except ValueError:
            unknown.append(game)
    return {
        "games": games,
        "fingerprints": fingerprints(db, games),
        "positions": sorted(positions),
        "unknown_games": unknown,
    }


def freeze_samples(db: Connection, samples: tuple[Sample, ...]) -> list[dict[str, Any]]:
    frozen = []
    for sample in samples:
        game_id = sample.game_id.hex if sample.game_id is not None else None
        board = None
        played_on = None
        fingerprint = None
        if sample.fen is not None:
            board = position(sample.fen)
        elif game_id is not None and sample.game_revision is not None and sample.ply is not None:
            if source_status(db, game_id, sample.game_revision) == "current":
                row = db.exec_driver_sql(
                    """SELECT coalesce(played_on, date(ended_at_ms / 1000, 'unixepoch')),
                              content_key FROM game WHERE id=?""",
                    (game_id,),
                ).one()
                played_on, fingerprint = row
                try:
                    board = game_positions(db, game_id, sample.ply).pop()
                except ValueError:
                    pass
        frozen.append(
            {
                **sample.model_dump(mode="json"),
                "game_id": game_id,
                "position": board,
                "played_on": played_on,
                "fingerprint": fingerprint,
            }
        )
    return frozen


def integrity_issues(
    db: Connection,
    revision: Revision,
    definition: dict[str, Any],
    samples: list[dict[str, Any]],
    review_exposure: dict[str, list[str]],
) -> list[str]:
    formative = definition["formation"]
    declared = definition["practice_exposure"]
    issues = [
        f"unknown_practice_positions:{game}"
        for game in sorted(set(declared["unknown_games"]) | set(review_exposure["unknown_games"]))
    ]
    issues.extend(sample_issues(samples, formative, declared, review_exposure))
    if formative["unknown_evidence"]:
        issues.append("unknown_formation_positions")
    if not sources_current(
        db, revision, samples + definition["competing_sources"] + definition["cohort_sources"]
    ):
        issues.append("stale_evidence")
    return issues


def sources_current(db: Connection, revision: Revision, samples: list[dict[str, Any]]) -> bool:
    evidence = revision_evidence(db, revision)
    return validation_current(db, {"samples": samples + evidence + cohort_sources(evidence)})


def pair_comparable(criterion: Criterion, samples: list[dict[str, Any]], arms: set[str]) -> bool:
    cohorts = [item["cohort"] for item in samples if item["arm"] in arms]
    return not cohorts or (
        all(cohort == cohorts[0] for cohort in cohorts)
        and cohorts[0]["unit"] == criterion.unit
        and cohorts[0]["opportunity"] == criterion.opportunity
    )


def hypothesis(db: Connection, revision: Revision) -> tuple[str, Proposal, bool]:
    row = db.exec_driver_sql(
        """SELECT h.category, r.content, r.number = (
               SELECT max(number) FROM hypothesis_revision WHERE hypothesis_id=h.id
           ) AS latest
           FROM hypothesis_revision r JOIN training_hypothesis h ON h.id=r.hypothesis_id
           WHERE r.hypothesis_id=? AND r.number=?""",
        revision,
    ).one_or_none()
    if row is None:
        raise ValueError("Unknown hypothesis revision.")
    return row.category, Proposal.model_validate_json(row.content), bool(row.latest)


class DiagnosticReviewStore:
    """Use the shared engine and restore admission gate in live callers."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def start_validation(
        self, record_id: UUID, revision: Revision, protocol: ValidationProtocol
    ) -> None:
        self._start("diagnostic_validation", record_id, revision, protocol)

    def start_intervention(
        self, record_id: UUID, revision: Revision, intervention: Intervention
    ) -> None:
        self._start("training_intervention", record_id, revision, intervention)

    def _start(
        self,
        kind: Kind,
        record_id: UUID,
        revision: Revision,
        protocol: ValidationProtocol | Intervention,
    ) -> None:
        payload = protocol.model_dump(mode="json")
        with write_transaction(self.engine) as db:
            existing = db.exec_driver_sql(
                f"SELECT hypothesis_id, number, definition FROM {kind} WHERE id=?",
                (str(record_id),),
            ).first()
            if existing is not None:
                if (existing.hypothesis_id, existing.number) == revision and json.loads(
                    existing.definition
                )["protocol"] == payload:
                    return
                raise ValueError("The record ID already belongs to a different definition.")
            _, proposal, latest = hypothesis(db, revision)
            if not latest or proposal.archived:
                raise ValueError("A protocol requires the current active hypothesis revision.")
            if isinstance(protocol, Intervention):
                self._check_intervention(db, revision, proposal, protocol)
                arms = {"baseline", "transfer_baseline"}
            else:
                arms = {"test", "comparison"} if protocol.comparison else {"test"}
            if any(sample.arm not in arms for sample in protocol.samples):
                raise ValueError("Sample arm is not valid for this protocol stage.")
            if len({sample.id for sample in protocol.samples}) != len(protocol.samples):
                raise ValueError("Sample IDs must be unique.")
            competing = [
                (
                    identity,
                    db.exec_driver_sql(
                        "SELECT max(number) FROM hypothesis_revision WHERE hypothesis_id=?",
                        (identity,),
                    ).scalar_one(),
                )
                for identity in alternatives(db, *revision)
            ]
            anchored = revision_evidence(db, revision)
            competing_evidence = [
                row for anchor in competing for row in revision_evidence(db, anchor)
            ]
            definition = {
                "protocol": payload,
                "samples": freeze_samples(db, protocol.samples),
                "formation": formation(db, revision, competing),
                "practice_exposure": freeze_exposure(db, protocol.exposure),
                "competing": competing,
                "competing_sources": [
                    {key: row[key] for key in ("id", "game_id", "game_revision")}
                    for row in competing_evidence
                ],
                "cohort_sources": cohort_sources(anchored + competing_evidence),
                "evidence_ids": [row["id"] for row in anchored],
                "mode": (
                    "experimental"
                    if isinstance(protocol, Intervention) and proposal.confidence == "probable"
                    else "confirmed"
                    if isinstance(protocol, Intervention)
                    else "diagnostic"
                ),
            }
            db.exec_driver_sql(
                f"INSERT INTO {kind}(id, hypothesis_id, number, definition) VALUES (?, ?, ?, ?)",
                (str(record_id), *revision, canonical(definition)),
            )

    @staticmethod
    def _check_intervention(
        db: Connection, revision: Revision, proposal: Proposal, protocol: Intervention
    ) -> None:
        if protocol.approval.decision != "agree":
            raise ValueError("An intervention requires explicit user approval.")
        issue = DiagnosticReviewStore._intervention_basis_issue(db, revision, proposal)
        if issue is not None:
            raise ValueError(issue)

    @staticmethod
    def _intervention_basis_issue(
        db: Connection, revision: Revision, proposal: Proposal
    ) -> str | None:
        if not sources_current(db, revision, []):
            return "An intervention requires current formative sources."
        if proposal.confidence == "probable":
            decided = db.exec_driver_sql(
                """SELECT definition, assessment FROM diagnostic_validation
                   WHERE hypothesis_id=? AND number=?
                   AND json_extract(assessment, '$.outcome') IN ('supported', 'rejected')""",
                revision,
            )
            if any(validation_current(db, json.loads(row.definition)) for row in decided):
                return "Experimental interventions require an unresolved diagnosis."
        elif not HypothesisStore._confirmation_current(db, *revision, proposal):
            return "An intervention requires a probable or currently confirmed hypothesis."
        return None

    def review_validation(self, record_id: UUID, review: ValidationReview) -> dict[str, Any]:
        return self._review("diagnostic_validation", record_id, review)

    def review_intervention(self, record_id: UUID, review: InterventionReview) -> dict[str, Any]:
        return self._review("training_intervention", record_id, review)

    def _review(
        self, kind: Kind, record_id: UUID, review: ValidationReview | InterventionReview
    ) -> dict[str, Any]:
        payload = review.model_dump(mode="json")
        with write_transaction(self.engine) as db:
            record = db.exec_driver_sql(
                f"SELECT hypothesis_id, number, definition, assessment FROM {kind} WHERE id=?",
                (str(record_id),),
            ).one_or_none()
            if record is None:
                raise ValueError("Unknown protocol.")
            if record.assessment is not None:
                assessment: dict[str, Any] = json.loads(record.assessment)
                if assessment["review"] == payload:
                    return assessment
                raise ValueError("A completed review is immutable.")
            assessment = self._assess(
                db, (record.hypothesis_id, record.number), json.loads(record.definition), review
            )
            encoded = canonical(assessment)
            db.exec_driver_sql(
                f"UPDATE {kind} SET assessment=?, assessed_at=CURRENT_TIMESTAMP WHERE id=?",
                (encoded, str(record_id)),
            )
            return assessment

    def preview_validation(self, record_id: UUID, review: ValidationReview) -> dict[str, Any]:
        with self.engine.connect() as db:
            row = db.exec_driver_sql(
                """SELECT hypothesis_id, number, definition FROM diagnostic_validation
                   WHERE id=? AND assessment IS NULL""",
                (str(record_id),),
            ).one_or_none()
            if row is None:
                raise ValueError("A preview requires a pending diagnostic protocol.")
            return self._assess(
                db, (row.hypothesis_id, row.number), json.loads(row.definition), review
            )

    def _assess(
        self,
        db: Connection,
        revision: Revision,
        definition: dict[str, Any],
        review: ValidationReview | InterventionReview,
    ) -> dict[str, Any]:
        samples = definition["samples"].copy()
        if isinstance(review, InterventionReview):
            if any(item.arm not in {"follow_up", "transfer"} for item in review.follow_up):
                raise ValueError("Only follow-up and transfer samples can be added at review.")
            samples.extend(freeze_samples(db, review.follow_up))
        sample_ids = {item["id"] for item in samples}
        measurements = {str(item.sample_id): item for item in review.measurements}
        if len(sample_ids) != len(samples):
            raise ValueError("Sample IDs must be unique.")
        if len(measurements) != len(review.measurements) or not measurements.keys() <= sample_ids:
            raise ValueError("Each measurement must address a distinct protocol sample.")
        practice_exposure = freeze_exposure(db, review.exposure)
        issues = integrity_issues(db, revision, definition, samples, practice_exposure)
        if isinstance(review, ValidationReview):
            assessment = self._validation(
                db, revision, definition, review, samples, measurements, issues
            )
        else:
            assessment = self._intervention(definition, review, samples, measurements, issues)
        assessment.update(
            review=review.model_dump(mode="json"),
            samples=samples,
            integrity_issues=issues,
            practice_exposure=practice_exposure,
        )
        return assessment

    @staticmethod
    def _validation(
        db: Connection,
        revision: Revision,
        definition: dict[str, Any],
        review: ValidationReview,
        samples: list[dict[str, Any]],
        measurements: dict[str, Measurement],
        issues: list[str],
    ) -> dict[str, Any]:
        category, proposal, latest = hypothesis(db, revision)
        evidence = revision_evidence(db, revision)
        counter_ids = {row["id"] for row in evidence if row["role"] == "counter"}
        if set(review.counterevidence) != counter_ids or set(review.competing_explanations) != {
            identity for identity, _ in definition["competing"]
        }:
            raise ValueError(
                "Review must explicitly address anchored counterevidence and alternatives."
            )
        if not set(review.user.positions) <= {(row["game_id"], row["ply"]) for row in evidence}:
            raise ValueError("Reviewed formative positions must belong to the anchored revision.")
        if not latest or proposal.archived:
            issues.append("superseded_or_archived_hypothesis")
        if not any(row["role"] == "support" for row in evidence):
            issues.append("missing_formative_support")
        protocol = definition["protocol"]
        criterion = Criterion.model_validate(protocol["criterion"])
        if not pair_comparable(criterion, samples, {"test", "comparison"}):
            issues.append("incomparable_cohorts")
        result = assess(
            criterion,
            samples,
            measurements,
            "test",
            "comparison" if protocol["comparison"] else None,
        )
        qualitative = review.qualitative
        if qualitative is not None and (
            not qualitative.sample_ids
            or not {str(item) for item in qualitative.sample_ids}
            <= {item["id"] for item in samples if item["arm"] == "test"}
        ):
            raise ValueError("Qualitative verification must cite independent test samples.")
        if category in {"calculation", "strategy"} and (
            qualitative is None or qualitative.finding == "uncertain"
        ):
            issues.append("qualitative_verification_required")
        outcome = "inconclusive"
        if not issues:
            if (
                result["finding"] == "meets"
                and review.user.decision == "agree"
                and (qualitative is None or qualitative.finding == "supports")
            ):
                outcome = "supported"
            elif (
                result["finding"] == "fails"
                and review.user.decision == "disagree"
                and (qualitative is None or qualitative.finding == "contradicts")
            ):
                outcome = "rejected"
        return {"outcome": outcome, "measurement": result}

    @staticmethod
    def _intervention(
        definition: dict[str, Any],
        review: InterventionReview,
        samples: list[dict[str, Any]],
        measurements: dict[str, Measurement],
        issues: list[str],
    ) -> dict[str, Any]:
        protocol = definition["protocol"]
        criterion = Criterion.model_validate(protocol["criterion"])
        transfer_criterion = Criterion.model_validate(protocol["transfer_criterion"])
        practice = assess(criterion, samples, measurements, "follow_up", "baseline")
        transfer = assess(
            transfer_criterion, samples, measurements, "transfer", "transfer_baseline"
        )
        if not pair_comparable(criterion, samples, {"baseline", "follow_up"}):
            practice["issues"].append("incomparable_cohorts")
        if not pair_comparable(transfer_criterion, samples, {"transfer_baseline", "transfer"}):
            transfer["issues"].append("incomparable_cohorts")
        dates = {
            arm: [item["played_on"] for item in samples if item["arm"] == arm]
            for arm in ("transfer_baseline", "transfer")
        }
        baseline_dates, transfer_dates = dates["transfer_baseline"], dates["transfer"]
        if (
            baseline_dates
            and transfer_dates
            and (
                None in baseline_dates + transfer_dates
                or max(baseline_dates) >= min(transfer_dates)
            )
        ):
            transfer["issues"].append("unverified_transfer_chronology")
        if not review.conditions_met:
            issues.append("review_conditions_unmet")
        outcome = "inconclusive"
        if not issues and not transfer["issues"] and not practice["issues"]:
            if transfer["finding"] == "meets" and review.user.decision == "agree":
                outcome = "effective"
            elif transfer["finding"] == "fails" and review.user.decision == "disagree":
                outcome = "ineffective"
        return {"outcome": outcome, "practice": practice, "real_game_transfer": transfer}

    def dashboard_state(self, revision: Revision) -> dict[str, Any]:
        with self.engine.connect() as db:
            _, proposal, latest = hypothesis(db, revision)
            can_start = (
                latest
                and not proposal.archived
                and self._intervention_basis_issue(db, revision, proposal) is None
            )
        history = self.history(revision)
        diagnostics = [
            row
            for row in history["diagnostic_validation"]
            if row["sources_current"] and row["hypothesis_current"]
        ]
        interventions = [
            row
            for row in history["training_intervention"]
            if row["sources_current"] and row["hypothesis_current"]
        ]
        decision = next(
            (row for row in reversed(diagnostics) if row["outcome"] in ("supported", "rejected")),
            None,
        )
        intervention = next(
            (row for row in reversed(interventions) if row["outcome"] == "pending"),
            interventions[-1] if interventions else None,
        )
        return {
            "pending_validation": next(
                (row["id"] for row in reversed(diagnostics) if row["outcome"] == "pending"), None
            ),
            "supported_validation": decision["id"]
            if decision and decision["outcome"] == "supported"
            else None,
            "rejected_validation": decision["id"]
            if decision and decision["outcome"] == "rejected"
            else None,
            "intervention": {
                "id": intervention["id"],
                "outcome": intervention["outcome"],
                "mode": intervention["definition"]["mode"],
            }
            if intervention
            else None,
            "can_start_intervention": can_start,
        }

    def history(self, revision: Revision) -> dict[str, list[dict[str, Any]]]:
        with self.engine.connect() as db:
            _, proposal, latest = hypothesis(db, revision)
            history = {}
            for kind in ("diagnostic_validation", "training_intervention"):
                records = []
                for row in db.exec_driver_sql(
                    f"""SELECT id, definition, assessment, created_at, assessed_at FROM {kind}
                        WHERE hypothesis_id=? AND number=? ORDER BY rowid""",
                    revision,
                ):
                    definition = json.loads(row.definition)
                    assessment = json.loads(row.assessment) if row.assessment is not None else None
                    records.append(
                        {
                            "id": row.id,
                            "definition": definition,
                            "assessment": assessment,
                            "outcome": assessment["outcome"]
                            if assessment is not None
                            else "pending",
                            "created_at": row.created_at,
                            "assessed_at": row.assessed_at,
                            "hypothesis_current": latest and not proposal.archived,
                            "sources_current": sources_current(
                                db,
                                revision,
                                (
                                    assessment["samples"]
                                    if assessment is not None
                                    else definition["samples"]
                                )
                                + definition["competing_sources"]
                                + definition["cohort_sources"],
                            ),
                        }
                    )
                history[kind] = records
            return history
