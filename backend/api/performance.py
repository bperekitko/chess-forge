from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import JSONResponse

from backend.modules.performance.cache import (
    GameOutsideReport,
    PerformanceCache,
    ReportUnavailable,
)
from backend.modules.performance.corpus import Key, PerformanceFilters


def performance_router(database: Path, cache: PerformanceCache | None = None) -> APIRouter:
    router = APIRouter()
    service = cache if cache is not None else PerformanceCache(database)

    def details(
        game_id: UUID,
        *,
        filters: PerformanceFilters | None = None,
        manifest_id: str | None = None,
    ) -> JSONResponse:
        try:
            data = service.get_detail(game_id, filters=filters, manifest_id=manifest_id)
        except ReportUnavailable:
            raise HTTPException(
                409, "Load the current Performance report before opening evidence."
            ) from None
        except GameOutsideReport:
            raise HTTPException(404, "The game is outside this Performance report.") from None
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

    @router.get("/api/analysis/performance")
    def performance(filters: Annotated[PerformanceFilters, Query()]) -> Response:
        if filters.evidence_game is not None:
            return details(filters.evidence_game, filters=filters)
        body, status = service.get_report(filters)
        return Response(
            body,
            media_type="application/json",
            headers={"Cache-Control": "no-store", "X-Performance-Cache": status},
        )

    @router.get("/api/analysis/performance/evidence/{manifest_id}/{game_id}")
    def evidence(manifest_id: Key, game_id: UUID) -> JSONResponse:
        return details(game_id, manifest_id=manifest_id)

    return router
