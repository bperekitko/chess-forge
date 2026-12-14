from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field

from backend.modules.analysis.queue import (
    Action,
    Job,
    ListedJob,
    Priority,
    QueueStatus,
    RequestSpec,
)
from backend.modules.analysis.standard import prepare_request
from backend.modules.analysis.store import AnalysisError
from backend.modules.analysis.worker import Worker
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError
from backend.modules.games.models import GameRecord


class StandardRequest(GameRecord):
    game_id: Annotated[UUID, Field(strict=False)]
    priority: Priority = 0
    fresh: bool = False


class QueueControl(GameRecord):
    paused: bool


class Change(GameRecord):
    action: Action
    priority: Priority | None = None


def analysis_queue_router() -> APIRouter:
    router = APIRouter(prefix="/api/analysis/jobs")

    def worker(request: Request, response: Response) -> Worker:
        response.headers["Cache-Control"] = "no-store"
        result: Worker = request.app.state.analysis_worker
        return result

    @router.get("")
    def list_jobs(
        request: Request,
        response: Response,
        after: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        active_only: bool = False,
    ) -> list[ListedJob]:
        return worker(request, response).queue.list_jobs(after, limit, active_only=active_only)

    @router.post("", status_code=201)
    def enqueue(data: RequestSpec, request: Request, response: Response) -> Job:
        return enqueue_batch([data], request, response)[0]

    @router.post("/standard", status_code=201)
    async def enqueue_standard(data: StandardRequest, request: Request, response: Response) -> Job:
        return (await enqueue_standard_batch([data], request, response))[0]

    @router.post("/standard/batch", status_code=201)
    async def enqueue_standard_batch(
        data: Annotated[list[StandardRequest], Field(min_length=1, max_length=100)],
        request: Request,
        response: Response,
    ) -> list[Job]:
        service = worker(request, response)
        if len({item.game_id for item in data}) != len(data):
            raise HTTPException(422, "Each game may appear only once in a batch.")
        try:
            async with service.engines.gate.enter() as granted:
                if not granted:
                    raise AnalysisError("A backup restoration is in progress.")
                store = service.queue.store

                def fingerprints() -> list[str]:
                    sources = []
                    for item in data:
                        try:
                            sources.append(store.source_fingerprint(item.game_id))
                        except AnalysisError as error:
                            raise AnalysisError(f"Game {item.game_id}: {error}") from None
                    return sources

                sources = await disk(fingerprints)
                if service.engines.gate.restoring:
                    raise AnalysisError("A backup restoration is in progress.")
                with service.engines.reserve_analysis() as owner:
                    first = data[0]
                    spec = await prepare_request(
                        first.game_id, first.priority, service.engines, owner
                    )
                    batch = [
                        (
                            spec.model_copy(
                                update={"game_id": item.game_id, "priority": item.priority}
                            ),
                            source,
                            item.fresh,
                        )
                        for item, source in zip(data, sources, strict=True)
                    ]
                    return await store.admitted(lambda: service.queue.admit_standard_batch(batch))
        except (AnalysisError, EngineError) as error:
            raise HTTPException(409, str(error)) from None

    @router.post("/batch", status_code=201)
    def enqueue_batch(
        data: Annotated[list[RequestSpec], Field(min_length=1, max_length=100)],
        request: Request,
        response: Response,
    ) -> list[Job]:
        try:
            return worker(request, response).queue.enqueue(data)
        except AnalysisError as error:
            raise HTTPException(409, str(error)) from None

    @router.get("/status")
    def status(request: Request, response: Response) -> QueueStatus:
        return worker(request, response).queue.status()

    @router.patch("/status")
    async def control(data: QueueControl, request: Request, response: Response) -> QueueStatus:
        queue = worker(request, response).queue
        try:
            return await queue.store.admitted(lambda: queue.set_paused(data.paused))
        except AnalysisError as error:
            raise HTTPException(409, str(error)) from None

    @router.get("/{run_id}")
    def detail(run_id: UUID, request: Request, response: Response) -> Job:
        try:
            return worker(request, response).queue.get(run_id)
        except AnalysisError as error:
            raise HTTPException(404, str(error)) from None

    @router.patch("/{run_id}")
    async def change(
        run_id: UUID,
        data: Change,
        request: Request,
        response: Response,
    ) -> Job:
        service = worker(request, response)
        try:
            if data.action == "resume":
                return await service.resume(run_id)
            return await service.queue.store.admitted(
                lambda: service.queue.change(run_id, data.action, data.priority)
            )
        except (AnalysisError, EngineError) as error:
            raise HTTPException(409, str(error)) from None

    return router
