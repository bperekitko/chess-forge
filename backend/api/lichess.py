from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from backend.api.online_source import source_errors
from backend.modules.games.lichess.models import (
    SOURCE_ID,
    Account,
    Confirmation,
    Filters,
    Status,
    Suppression,
)
from backend.modules.games.lichess.service import Lichess
from backend.modules.games.online_models import RestoreOutcome, Review, ReviewDecision


async def local_source(request: Request, response: Response) -> AsyncIterator[Lichess]:
    async with source_errors(response, "Lichess"):
        yield request.app.state.lichess


Source = Annotated[Lichess, Depends(local_source)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Limit = Annotated[int, Query(ge=1, le=50)]
GameID = Annotated[str, Path(pattern=SOURCE_ID)]


def lichess_router() -> APIRouter:
    router = APIRouter(prefix="/api/game-sources/lichess")

    @router.get("")
    async def status(source: Source) -> Status:
        return await source.status()

    @router.put("/account")
    async def account(selection: Confirmation, source: Source) -> Account:
        return await source.configure(selection)

    @router.put("/filters")
    async def filters(selection: Filters, source: Source) -> Account:
        return await source.filters(selection)

    @router.post("/sync", status_code=202)
    async def sync(source: Source) -> dict[str, str]:
        await source.start()
        return {"status": "accepted"}

    @router.get("/reviews")
    async def reviews(source: Source, offset: Offset = 0, limit: Limit = 25) -> list[Review]:
        return await source.reviews(offset, limit)

    @router.get("/reviews/{review_id}")
    async def review(review_id: UUID, source: Source) -> Review:
        rows = await source.reviews(0, 1, review_id)
        if not rows:
            raise HTTPException(404, "Review is unavailable.")
        return rows[0]

    @router.post("/reviews/{review_id}")
    async def decide(
        review_id: UUID, decision: ReviewDecision, source: Source
    ) -> dict[str, UUID | None]:
        return {"game_id": await source.decide(review_id, decision)}

    @router.delete("/games/{game_id}", status_code=204)
    async def delete_game(game_id: UUID, source: Source) -> None:
        await source.delete_game(game_id)

    @router.get("/suppressed")
    async def suppressed(
        source: Source, offset: Offset = 0, limit: Limit = 25
    ) -> list[Suppression]:
        return await source.suppressions(offset, limit)

    @router.post("/suppressed/{external_id}/restore")
    async def reimport(external_id: GameID, source: Source) -> dict[str, RestoreOutcome]:
        return {"outcome": await source.restore_game(external_id)}

    return router
