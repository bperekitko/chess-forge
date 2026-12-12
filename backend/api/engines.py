import asyncio
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from backend.modules.engines.analysis import Diagnostics, Position, Result
from backend.modules.engines.benchmark import BenchmarkJob
from backend.modules.engines.hardware import Hardware, cpu_counters, cpu_percent, detect_hardware
from backend.modules.engines.io import disk
from backend.modules.engines.releases import TAG, EngineError, Release
from backend.modules.engines.resources import Profile, Settings
from backend.modules.engines.service import (
    BenchmarkView,
    Candidate,
    Engines,
    Job,
    ResourceStatus,
    Status,
    Update,
)


class Confirmed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_consent(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Confirm the Stockfish operation explicitly.")
        return value


class ResourceUpdate(Settings, Confirmed):
    profile: Profile = Field()


class Existing(Confirmed):
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096, pattern=r"^/[^\x00]+$")]


class Install(Confirmed):
    tag: Annotated[str, StringConstraints(pattern=f"^{TAG}$")]


class Rollback(Confirmed):
    installation_id: UUID


def _service(request: Request, response: Response) -> Engines:
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.engines  # type: ignore[no-any-return]


def _http_error(error: EngineError) -> HTTPException:
    status = 409 if error.code == "busy" else 503 if error.code == "network" else 422
    return HTTPException(status, {"code": error.code, "message": str(error)})


def engine_router() -> APIRouter:
    router = APIRouter(prefix="/api/engines")

    @router.get("")
    def status(request: Request, response: Response) -> Status:
        return _service(request, response).status()

    @router.get("/analysis")
    async def diagnostics(request: Request, response: Response) -> Diagnostics:
        return _service(request, response).analysis.diagnostics()

    @router.post("/analysis")
    async def analyze(data: Position, request: Request, response: Response) -> Result:
        service = _service(request, response)
        if service.operation_busy:
            raise _http_error(EngineError("busy", "Another Stockfish operation is in progress."))
        try:
            return await service.analysis.run(
                data, service.analysis_selection, service.analysis_resources
            )
        except EngineError as error:
            status = {
                "busy": 409,
                "cancelled": 409,
                "unsupported": 422,
                "unsafe_custom": 422,
                "uci_timeout": 504,
            }.get(error.code, 503)
            raise HTTPException(status, {"code": error.code, "message": str(error)}) from None

    @router.delete("/analysis", status_code=204)
    async def cancel_analysis(request: Request, response: Response) -> None:
        try:
            cancelled = await _service(request, response).analysis.cancel()
        except EngineError as error:
            raise _http_error(error) from None
        if not cancelled:
            raise HTTPException(404, "No active Stockfish analysis.")

    @router.get("/hardware")
    async def hardware(request: Request, response: Response) -> Hardware:
        _service(request, response)
        first = cpu_counters()
        await asyncio.sleep(0.1)
        utilization = cpu_percent(first, cpu_counters())
        result = await disk(detect_hardware)
        return result.model_copy(update={"cpu_utilization_percent": utilization})

    @router.get("/resources")
    async def resources(request: Request, response: Response) -> ResourceStatus:
        return await _service(request, response).resource_status()

    @router.put("/resources")
    async def configure_resources(
        data: ResourceUpdate, request: Request, response: Response
    ) -> ResourceStatus:
        try:
            settings = Settings.model_validate(data.model_dump(exclude={"confirmed"}))
            return await _service(request, response).configure_resources(settings)
        except EngineError as error:
            raise _http_error(error) from None

    @router.post("/benchmarks", status_code=202)
    async def start_benchmark(
        data: Confirmed, request: Request, response: Response
    ) -> BenchmarkJob:
        try:
            return _service(request, response).begin_benchmark()
        except EngineError as error:
            raise _http_error(error) from None

    @router.get("/benchmarks/active")
    async def benchmark_progress(request: Request, response: Response) -> BenchmarkJob:
        job = _service(request, response).benchmark_job
        if job is None:
            raise HTTPException(404, "No benchmark has been started.")
        return job

    @router.delete("/benchmarks/active", status_code=204)
    async def cancel_benchmark(request: Request, response: Response) -> None:
        service = _service(request, response)
        if not await service.cancel_benchmark():
            if service.saving_benchmark:
                raise HTTPException(409, "Benchmark results are being saved.")
            raise HTTPException(404, "No active benchmark.")

    @router.get("/benchmarks")
    def benchmark_history(
        request: Request,
        response: Response,
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[BenchmarkView]:
        service = _service(request, response)
        return service.benchmark_views(service.resource_store.history(limit, offset))

    @router.get("/benchmarks/{identity}")
    def benchmark_detail(identity: UUID, request: Request, response: Response) -> BenchmarkView:
        service = _service(request, response)
        result = service.resource_store.benchmark(identity)
        if result is None:
            raise HTTPException(404, "No completed benchmark has that ID.")
        return service.benchmark_views([result])[0]

    @router.get("/discovery")
    def discovery(request: Request, response: Response) -> list[Candidate]:
        return _service(request, response).discovery()

    @router.get("/releases/latest")
    async def latest(request: Request, response: Response) -> Release:
        service = _service(request, response)
        try:
            return await service.releases.release(service.host)
        except EngineError as error:
            raise _http_error(error) from None

    @router.get("/updates")
    async def updates(request: Request, response: Response) -> Update:
        try:
            return await _service(request, response).update()
        except EngineError as error:
            raise _http_error(error) from None

    @router.get("/operations/{identity}")
    async def operation(identity: UUID, request: Request, response: Response) -> Job:
        job = _service(request, response).job
        if job is None or job.id != identity:
            raise HTTPException(404, "Stockfish operation status is unavailable.")
        return job

    @router.post("/selection", status_code=202)
    async def select(data: Existing, request: Request, response: Response) -> Job:
        service = _service(request, response)
        try:
            return service.begin(
                "select", lambda job, epoch: service.select(Path(data.path), job, epoch)
            )
        except EngineError as error:
            raise _http_error(error) from None

    @router.post("/installations", status_code=202)
    async def install(data: Install, request: Request, response: Response) -> Job:
        service = _service(request, response)
        try:
            return service.begin(
                "install", lambda job, epoch: service.install(data.tag, job, epoch)
            )
        except EngineError as error:
            raise _http_error(error) from None

    @router.post("/rollback", status_code=202)
    async def rollback(data: Rollback, request: Request, response: Response) -> Job:
        service = _service(request, response)
        try:
            return service.begin(
                "rollback", lambda job, epoch: service.rollback(data.installation_id, job, epoch)
            )
        except EngineError as error:
            raise _http_error(error) from None

    return router
