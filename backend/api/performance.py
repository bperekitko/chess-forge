from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from backend.modules.performance.corpus import PerformanceFilters, read_corpus
from backend.modules.performance.report import performance_report


def performance_router(database: Path) -> APIRouter:
    router = APIRouter()

    @router.get("/api/analysis/performance")
    def performance(filters: Annotated[PerformanceFilters, Query()]) -> JSONResponse:
        report = performance_report(read_corpus(database, filters), filters)
        return JSONResponse(jsonable_encoder(report), headers={"Cache-Control": "no-store"})

    return router
