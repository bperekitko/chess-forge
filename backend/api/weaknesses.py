"""Local dashboard access to revision-bound weakness review services."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.routing import APIRoute
from sqlalchemy import Engine
from starlette.requests import Request
from starlette.responses import Response

from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.weakness.diagnostic_review import (
    DiagnosticReviewStore,
    Intervention,
    InterventionReview,
    ValidationProtocol,
    ValidationReview,
)
from backend.modules.weakness.hypotheses import Evidence, HypothesisStore, Proposal, Review
from backend.modules.weakness.priorities import PriorityConflict, PriorityRequest, PriorityStore
from backend.modules.weakness.refresh import EvidenceRefresh, RefreshConflict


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
        return {
            "snapshot": snapshot,
            "snapshots": [{"id": row["id"], "created_at": row["created_at"]} for row in history],
            "candidates": refresh.candidates(snapshot["id"]) if snapshot else [],
            "active": priorities.active(),
            "hypotheses": [
                {"id": identity, "category": key[0], **hypotheses.history(identity)[-1]}
                for identity, key in hypotheses.identities().items()
            ],
        }

    @router.post("/refresh")
    def update_scope(filters: PerformanceFilters) -> None:
        refresh.refresh(filters)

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
