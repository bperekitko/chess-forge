"""Local dashboard access to revision-bound weakness review services."""

import json
from collections.abc import Callable, Coroutine
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.routing import APIRoute
from pydantic import Field
from sqlalchemy import Engine
from starlette.requests import Request
from starlette.responses import Response

from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.weakness.diagnostic_review import (
    DiagnosticReviewStore,
    Exposure,
    Intervention,
    InterventionReview,
    ValidationProtocol,
    ValidationReview,
    cohort_sources,
    formation,
    freeze_exposure,
    freeze_samples,
    integrity_issues,
    revision_evidence,
)
from backend.modules.weakness.evidence_positions import game_positions
from backend.modules.weakness.hypotheses import (
    Evidence,
    HypothesisStore,
    NonBlank,
    Proposal,
    Record,
    Review,
    alternatives,
    source_status,
)
from backend.modules.weakness.priorities import PriorityConflict, PriorityRequest, PriorityStore
from backend.modules.weakness.refresh import (
    EvidenceRefresh,
    RefreshConflict,
    changes,
    ledger,
    scope_key,
)
from backend.modules.weakness.review_measurements import Sample


class PickedEvidence(Record):
    game_id: UUID
    game_revision: int = Field(ge=0)
    ply: int = Field(gt=0)
    role: Literal["support", "counter"]
    note: NonBlank


class HypothesisDraft(Record):
    category: NonBlank
    statement: NonBlank
    methodology: NonBlank
    rationale: NonBlank
    confidence: Literal["insufficient_evidence", "suspected", "probable"]
    filters: PerformanceFilters = Field(default_factory=PerformanceFilters)
    retained: dict[int, Literal["support", "counter"]] = Field(default_factory=dict)
    evidence: tuple[PickedEvidence, ...] = ()
    competing: tuple[int, ...] = ()
    candidate_snapshot: int | None = None
    candidate_rule: str | None = None


class Roster(Record):
    samples: tuple[Sample, ...]
    exposure: Exposure


def saved_evidence(item: dict[str, Any], role: str) -> Evidence:
    return Evidence.model_validate(
        {
            **{key: item[key] for key in ("game_id", "ply", "game_revision", "snapshot")},
            "role": role,
        }
    )


class ReviewRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def review(request: Request) -> Response:
            try:
                return await handle(request)
            except (PriorityConflict, RefreshConflict) as error:
                raise HTTPException(409, str(error)) from error
            except ValueError as error:
                raise HTTPException(422, str(error)) from error

        return review


def weaknesses_router(engine: Engine, refresh: EvidenceRefresh) -> APIRouter:
    router = APIRouter(prefix="/api/analysis/weaknesses", route_class=ReviewRoute)
    hypotheses = HypothesisStore(engine)
    priorities = PriorityStore(engine)
    reviews = DiagnosticReviewStore(engine)

    @router.get("")
    def dashboard(filters: Annotated[PerformanceFilters, Query()]) -> dict[str, Any]:
        history = refresh.history(filters) if filters.cohort else []
        snapshot = history[-1] if history else None
        current_hypotheses = []
        selected_scope = scope_key(filters)
        for identity, key in hypotheses.identities().items():
            revision = hypotheses.history(identity)[-1]
            current_hypotheses.append(
                {
                    "id": identity,
                    "category": key[0],
                    "in_scope": key[1] == selected_scope,
                    **revision,
                    "workflow": reviews.dashboard_state((identity, revision["number"])),
                }
            )
        return {
            "snapshot": snapshot,
            "snapshots": [{"id": row["id"], "created_at": row["created_at"]} for row in history],
            "candidates": refresh.candidates(snapshot["id"]) if snapshot else [],
            "active": priorities.active(),
            "hypotheses": current_hypotheses,
        }

    @router.post("/refresh")
    def update_scope(filters: PerformanceFilters) -> None:
        refresh.refresh(filters)

    @router.get("/games")
    def games(search: str = "", offset: Annotated[int, Query(ge=0)] = 0) -> list[dict[str, Any]]:
        with engine.connect() as db:
            return [
                dict(row)
                for row in db.exec_driver_sql(
                    """SELECT id, white_name, black_name, played_on, result,
                          included_in_diagnostics FROM game
                   WHERE instr(lower(coalesce(white_name,'') || ' ' ||
                         coalesce(black_name,'') || ' ' || coalesce(played_on,'')), lower(?)) > 0
                      OR ? = ''
                   ORDER BY coalesce(played_on, date(ended_at_ms / 1000, 'unixepoch')) DESC, id
                   LIMIT 30 OFFSET ?""",
                    (search.strip(), search.strip(), offset),
                ).mappings()
            ]

    @router.get("/games/{game_id}/positions")
    def positions(game_id: UUID) -> dict[str, Any]:
        with engine.connect() as db:
            row = db.exec_driver_sql(
                """SELECT coalesce(ar.revision, 0), game.included_in_diagnostics
                   FROM game LEFT JOIN analytics_revision ar ON ar.game_id=game.id
                   WHERE game.id=?""",
                (game_id.hex,),
            ).first()
            if row is None:
                raise HTTPException(404, "Source game is unavailable.")
            return {
                "revision": row[0],
                "current": bool(row[1]),
                "positions": [
                    dict(move)
                    for move in db.exec_driver_sql(
                        "SELECT ply, san FROM game_move WHERE game_id=? ORDER BY ply",
                        (game_id.hex,),
                    ).mappings()
                ],
            }

    @router.post("/hypotheses/{identity}/{revision}/roster")
    def check_roster(identity: int, revision: int, roster: Roster) -> dict[str, Any]:
        with engine.connect() as db:
            row = db.exec_driver_sql(
                "SELECT 1 FROM hypothesis_revision WHERE hypothesis_id=? AND number=?",
                (identity, revision),
            ).first()
            if row is None:
                raise HTTPException(404, "Hypothesis revision unavailable.")
            competing = [
                (
                    key,
                    db.exec_driver_sql(
                        "SELECT max(number) FROM hypothesis_revision WHERE hypothesis_id=?", (key,)
                    ).scalar_one(),
                )
                for key in alternatives(db, identity, revision)
            ]
            sources = [item for anchor in competing for item in revision_evidence(db, anchor)]
            exposure = freeze_exposure(db, roster.exposure)
            frozen = freeze_samples(db, roster.samples)
            definition = {
                "formation": formation(db, (identity, revision), competing),
                "practice_exposure": exposure,
                "competing_sources": sources,
                "cohort_sources": cohort_sources(sources),
            }
            return {
                "issues": integrity_issues(db, (identity, revision), definition, frozen, exposure),
                "samples": [
                    {
                        "id": item["id"],
                        "arm": item["arm"],
                        "verified": item["position"] is not None,
                        "status": source_status(db, item["game_id"], item["game_revision"])
                        if item["game_id"]
                        else "standalone",
                    }
                    for item in frozen
                ],
            }

    @router.get("/snapshots/{before}/{after}")
    def compare_snapshots(before: int, after: int) -> dict[str, Any]:
        with engine.connect() as db:
            rows = db.exec_driver_sql(
                "SELECT id, scope, content FROM weakness_refresh WHERE id IN (?, ?)",
                (before, after),
            ).all()
            if len(rows) != 2 or before >= after or rows[0].scope != rows[1].scope:
                raise HTTPException(422, "Choose two ordered snapshots from the same scope.")
            data = {row.id: json.loads(row.content) for row in rows}
            older, newer = data[before], data[after]
            return {
                "changes": changes(db, older, newer),
                "sources": [
                    {"game_id": game, "status": status, "snapshot": identity}
                    for identity, snapshot in ((before, older), (after, newer))
                    for game, version in (snapshot["sources"] | snapshot["prior_sources"]).items()
                    if (status := source_status(db, game, version)) != "current"
                ],
                "metrics": [older["metrics"], newer["metrics"]],
            }

    def save_draft(
        draft: HypothesisDraft, identity: int | None = None, revision: int = 0
    ) -> tuple[int, int]:
        key = (draft.category, scope_key(draft.filters), draft.statement)
        evidence: dict[tuple[str, int], Evidence] = {}
        if identity is not None:
            history = hypotheses.history(identity)
            if not history or history[-1]["number"] != revision:
                raise HTTPException(409, "Hypothesis revision changed. Reload before editing.")
            key = hypotheses.identities()[identity]
            by_id = {item["id"]: item for item in history[-1]["evidence"]}
            if not draft.retained.keys() <= by_id.keys() or identity in draft.competing:
                raise ValueError("Invalid evidence or competing explanation for this revision.")
            for evidence_id, role in draft.retained.items():
                item = saved_evidence(by_id[evidence_id], role)
                evidence[item.game_id, item.ply] = item
        candidate_ledger = None
        if draft.candidate_snapshot is not None and draft.candidate_rule is not None:
            with engine.connect() as db:
                candidate_ledger = ledger(db)
            match = next(
                (
                    item
                    for item in refresh.candidates(draft.candidate_snapshot)
                    if item["rule"] == draft.candidate_rule
                    and item["fresh"]
                    and item["hypothesis_id"] == identity
                ),
                None,
            )
            if match is None:
                raise HTTPException(409, "Candidate source changed. Refresh evidence and retry.")
            key = (match["identity"][0], match["identity"][1], match["identity"][2])
            for item in refresh.candidate_evidence(draft.candidate_snapshot, draft.candidate_rule):
                evidence[item.game_id, item.ply] = item
        with engine.connect() as db:
            for picked in draft.evidence:
                game = picked.game_id.hex
                if source_status(db, game, picked.game_revision) != "current":
                    raise HTTPException(409, "Selected game evidence changed. Select it again.")
                board = next(iter(game_positions(db, game, picked.ply)))
                evidence[game, picked.ply] = Evidence(
                    game_id=game,
                    ply=picked.ply,
                    game_revision=picked.game_revision,
                    role=picked.role,
                    snapshot={
                        "provenance": "manual_game_review",
                        "finding": {
                            "position": board,
                            "note": picked.note,
                            "viewer": f"/analysis/games/{picked.game_id}?ply={picked.ply}",
                        },
                    },
                )
        return hypotheses.save(
            key,
            Proposal(
                statement=draft.statement,
                methodology=draft.methodology,
                rationale=draft.rationale,
                confidence=draft.confidence,
            ),
            expected_revision=revision,
            evidence=tuple(evidence.values()),
            competing=draft.competing,
            expected_analytics_revision=candidate_ledger,
            require_current=tuple(
                (item.game_id.hex, item.game_revision) for item in draft.evidence
            ),
        )

    @router.post("/hypotheses")
    def author(draft: HypothesisDraft) -> tuple[int, int]:
        return save_draft(draft)

    @router.post("/hypotheses/{identity}/{revision}")
    def revise(identity: int, revision: int, draft: HypothesisDraft) -> tuple[int, int]:
        return save_draft(draft, identity, revision)

    @router.get("/hypotheses/{identity}")
    def detail(identity: int) -> dict[str, Any]:
        history = hypotheses.history(identity)
        if not history:
            raise HTTPException(404, "Hypothesis unavailable.")
        return {
            "history": history,
            "reconciled": refresh.reconcile_hypothesis(identity),
            "priorities": priorities.history(identity),
            "reviews": {
                row["number"]: reviews.history((identity, row["number"])) for row in history
            },
        }

    @router.post("/snapshots/{snapshot_id}/candidates/{rule}")
    def create_candidate(snapshot_id: int, rule: str, proposal: Proposal) -> tuple[int, int]:
        candidate = next(
            (item for item in refresh.candidates(snapshot_id) if item["rule"] == rule), None
        )
        if candidate is None or candidate["hypothesis_proposal"] != "create":
            raise HTTPException(409, "Candidate is no longer available for creation.")
        return hypotheses.save(
            (candidate["identity"][0], candidate["identity"][1], candidate["identity"][2]),
            proposal,
            evidence=refresh.candidate_evidence(snapshot_id, rule),
        )

    @router.post("/hypotheses/{identity}/{revision}/confirm/{record_id}")
    def confirm(identity: int, revision: int, record_id: UUID) -> tuple[int, int]:
        history = hypotheses.history(identity)
        if not history or history[-1]["number"] != revision:
            raise HTTPException(409, "Hypothesis revision has changed.")
        row = history[-1]
        record = next(
            (
                item
                for item in reviews.history((identity, revision))["diagnostic_validation"]
                if item["id"] == str(record_id) and item["outcome"] == "supported"
            ),
            None,
        )
        if record is None:
            raise HTTPException(422, "Confirmation requires a supported validation.")
        return hypotheses.save(
            hypotheses.identities()[identity],
            Proposal.model_validate(
                {
                    **row["proposal"].model_dump(),
                    "confidence": "confirmed",
                    "validation_id": record_id,
                    "review": record["assessment"]["review"]["user"],
                }
            ),
            expected_revision=revision,
            evidence=tuple(
                Evidence.model_validate(
                    {
                        key: item[key]
                        for key in ("game_id", "ply", "game_revision", "snapshot", "role")
                    }
                )
                for item in row["evidence"]
            ),
            competing=tuple(row["alternatives"]),
        )

    @router.post("/hypotheses/{identity}/{revision}/priorities/{record_id}")
    def propose(
        identity: int,
        revision: int,
        record_id: UUID,
        request: PriorityRequest,
        refresh_id: int | None = None,
    ) -> None:
        priorities.propose(record_id, (identity, revision), request, refresh_id=refresh_id)

    @router.post("/priorities/{record_id}")
    def decide(record_id: UUID, review: Review) -> str:
        return priorities.decide(record_id, review)

    @router.post("/hypotheses/{identity}/{revision}/validation/{record_id}")
    def start_validation(
        identity: int, revision: int, record_id: UUID, protocol: ValidationProtocol
    ) -> None:
        reviews.start_validation(record_id, (identity, revision), protocol)

    @router.post("/hypotheses/{identity}/{revision}/intervention/{record_id}")
    def start_intervention(
        identity: int, revision: int, record_id: UUID, intervention: Intervention
    ) -> None:
        reviews.start_intervention(record_id, (identity, revision), intervention)

    @router.post("/validation/{record_id}/preview")
    def preview(record_id: UUID, review: ValidationReview) -> dict[str, Any]:
        return reviews.preview_validation(record_id, review)

    @router.post("/validation/{record_id}")
    def review_validation(record_id: UUID, review: ValidationReview) -> dict[str, Any]:
        return reviews.review_validation(record_id, review)

    @router.post("/intervention/{record_id}")
    def review_intervention(record_id: UUID, review: InterventionReview) -> dict[str, Any]:
        return reviews.review_intervention(record_id, review)

    @router.get("/forms")
    def forms() -> dict[str, Any]:
        return {
            model.__name__: model.model_json_schema()
            for model in (ValidationProtocol, ValidationReview, Intervention, InterventionReview)
        }

    return router
